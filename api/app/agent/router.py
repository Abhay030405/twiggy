"""Deterministic command routing. Only the approval gate may authorize placement."""

import re
import time

from ..cart import missing
from ..db import history, transact

YES = {
    "yes",
    "haan",
    "haan ji",
    "confirm",
    "place it",
    "order kar do",
    "haan order kar do",
}
REVIEW = {
    "preview",
    "checkout",
    "check out",
    "review",
    "review bag",
    "review my bag",
    "review order",
    "review my order",
    "place order",
    "order now",
    "order it",
    "order my bag",
}
MILDER = r"(?:less spicy|milder|less hot|kam teekha|kam spicy)"
# "Change the paneer to something milder" swaps too. A named target, as in
# "change it to a dosa", and an amount, as in "make it two", are not swaps.
SWAP = re.compile(
    r"\b(?:swap|replace|badlo|badal do|ki jagah)\b"
    r"|\b(?:change|make) (?:it|that|this|(?:the|my)(?: (?!to\b|into\b|for\b|with\b)\w+){1,4})"
    r" (?:(?:to|into|for|with) )?(?:(?:something|a|bit|little|much|one) )*" + MILDER + r"\b"
)
COMMAND = re.compile(r"^(?:please )?(?:order|get me|buy|add to (?:my )?(?:bag|cart))\b")


def prompt(token, turn):
    if turn.reply_to:
        prior = history(token, turn.conversation_id, turn.reply_to)
        if prior and prior[0]["action"] in ("preview", "again"):
            return prior[0]["quote"]
        return {}
    # Legacy bag checkout explicitly sends the quote and the stage on screen.
    if not turn.web and turn.confirmation_id:
        return dict(confirmation_id=turn.confirmation_id, first_yes=turn.first_yes)
    return {}


def approve(token, turn, lease, decline):
    shown = prompt(token, turn)

    def gate(s):
        q = s["quote"]
        if (
            not q
            or q["confirmation_id"] != shown.get("confirmation_id")
            or q["expires_at"] <= time.time()
            or q.get("first_yes") != shown.get("first_yes")
        ):
            return None
        if decline:
            s["quote"] = None
            return None
        if need := missing(s):
            return dict(setup=need)
        if q["requires_high_value_ack"]:
            if not q.get("first_yes"):
                q["first_yes"] = turn.turn_id
                return dict(again=q)
            if q["first_yes"] == turn.turn_id:
                return None
        return dict(approved=q["confirmation_id"], high=q["requires_high_value_ack"])

    return transact(token, gate, lease=lease, effect="decision")


async def replace(call, text, focus, reply, extract, expected=None):
    cart = await call("view_cart")
    if expected is not None and cart["version"] != expected:
        return reply("Your bag changed. Which dish should I replace now?", "clarify")
    lines = cart["lines"]
    if not lines:
        return reply("Which dish should I add to your empty bag?", "clarify")
    if not re.search(MILDER, text):
        return reply(
            "Which dish would you like to swap for a milder option?", "clarify"
        )
    excluded, limits = extract(text)
    if (
        excluded
        or limits.keys() - {"min_spice"}
        or re.search(r"\b(no|without|except|avoid|bina|allergic)\b", text)
    ):
        return reply(
            "Please set those restrictions in Preferences before swapping. Your bag is unchanged.",
            "clarify",
        )
    source = re.sub(r"^.*?\b(?:swap|replace|change|make)\b", "", text)
    source = re.split(r"\b(for|with|to|into|ki jagah)\b", source)[0]
    words = set(re.findall(r"\w+", source)) - {
        "swap",
        "replace",
        "change",
        "make",
        "actually",
        "that",
        "this",
        "dish",
        "one",
        "bit",
        "little",
        "much",
        "milder",
        "hot",
        "my",
        "the",
        "a",
        "it",
        "please",
        "badlo",
        "badal",
        "do",
        "ko",
        "less",
        "spicy",
        "kam",
        "teekha",
        "something",
        "can",
        "you",
    }
    scores = [
        len(
            words.intersection(
                re.findall(r"\w+", d["name"].lower()) + [d["id"].lower()]
            )
        )
        for d in lines
    ]
    possible = [
        d for d, n in zip(lines, scores) if n == max(scores) and (n or not words)
    ]
    if not words and focus:
        possible = [d for d in lines if d["id"] == focus]
    if len(possible) != 1:
        options = possible or lines
        return reply(
            "Which dish should I replace? "
            + ", ".join(d["name"] + " (" + d["id"] + ")" for d in options),
            "clarify",
            choice=dict(ids=[d["id"] for d in options], version=cart["version"]),
        )
    old = possible[0]
    menu = await call("get_menu", restaurant_id=old["restaurant_id"])
    remaining = cart["total"] - old["price"] * old["quantity"]
    profile = await call("get_profile")

    def family(d):
        words = d["name"].lower().split()
        for kind, group in enumerate(
            (
                "gulab jamun ice rasmalai brownie kheer kulfi cake sweet jalebi halwa",
                "lassi coffee chai juice shake soda cola",
                "naan roti paratha bread kulcha",
                "rice biryani pulao",
                "roll wrap sandwich burger pizza",
            )
        ):
            if set(words).intersection(group.split()):
                return kind
        return 5

    def rank(d):
        overlap = set(d["name"].lower().split()).intersection(
            old["name"].lower().split()
        )
        return (-len(overlap), abs(d["price"] - old["price"]), d["id"])

    eligible = [
        d
        for d in menu.get("dishes", [])
        if d["safe_for_you"]
        and d["spice_level"] < old["spice_level"]
        and family(d) == family(old)
        and d["veg_type"] == old["veg_type"]
        and remaining + d["price"] * old["quantity"] <= (profile.get("cap") or 999999)
        and old["quantity"]
        + sum(line["quantity"] for line in lines if line["id"] == d["id"])
        <= 20
    ]
    if not eligible:
        return reply(
            "I couldn't find a milder match within your restrictions. Your bag is unchanged.",
            "no_match",
        )
    new = min(eligible, key=rank)
    result = await call(
        "replace_cart_item",
        source_dish_id=old["id"],
        replacement_dish_id=new["id"],
        expected_version=cart["version"],
    )
    if "code" in result:
        return reply(
            "I couldn't make that swap. Review your current bag first.", "blocked"
        )
    return f"Swapped {old['quantity']} × {old['name']} ({old['spice_level']}/5) for {new['name']} ({new['spice_level']}/5). "
