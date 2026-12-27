import asyncio
import json
import re
import time
import uuid

import httpx
from fastapi import HTTPException
from pydantic import BaseModel, Field

from ..cart import release
from ..catalog import dishes, restaurants
from ..db import transact
from ..mcp_server import contracts as out
from ..mcp_server import delegation
from ..policy import ALIASES, match_text, normalize
from . import extras
from .provider import interpret
from .router import COMMAND, REVIEW, SWAP, YES, approve, history, replace
from .table import refuses, respond


class Turn(BaseModel):
    text: str = Field(min_length=1, max_length=500)
    turn_id: str = Field(
        default_factory=lambda: uuid.uuid4().hex, max_length=80, min_length=1
    )
    confirmation_id: str | None = None
    conversation_id: str = Field(default="default", min_length=1, max_length=80)
    reply_to: str | None = Field(default=None, max_length=80)
    choice_id: str | None = Field(default=None, max_length=80)
    first_yes: str | None = Field(default=None, max_length=80)
    order_id: str | None = Field(default=None, max_length=80)
    web: bool = False
    readonly: bool = False
    suggest: bool = False
    focus: str | None = Field(default=None, max_length=16)


NUMBERS = {
    word: value
    for value, words in enumerate(
        "ek one,do two,teen three,char chaar four,paanch five,six,seven,eight,nine,ten".split(
            ","
        ),
        1,
    )
    for word in words.split()
}
COUNT = r"(\d+|" + "|".join(NUMBERS) + ")"
EDIT = r"\b(make it|ek aur|swap it)\b"
MILD = r"\b(?:kam teekha|(?:not|less|no|non|without)[ -](?:too |very |so )?(?:spicy|teekha))\b"


def number(word):
    return int(word) if word.isdigit() else NUMBERS[word]


def extract(text):
    text = match_text(text)
    constraints = {}
    exclusions = []
    for value in [w for words in ALIASES.values() for w in words.split()] + [
        "nut",
        "nuts",
        "tree nut",
        "seafood",
        "tree nuts",
    ]:
        if re.search(
            rf"\b(?:(?:without|no|allergic to|avoid|bina) {value}\b|{value}[ -](?:free|allergy|nahi|mat)\b)",
            text,
        ):
            exclusions.extend(normalize([value]))
    if re.search(r"\b(jain|bina pyaaz lahsun)\b", text):
        constraints["request_diet"] = "jain"
    elif re.search(r"(?<!non-)(?<!non )(?<!not )\b(veg|vegetarian)\b", text):
        constraints["request_diet"] = "veg"
    if m := re.search(
        r"(under|below|within|max|up to) (?:rs\.?|₹)?\s*(\d+)(?!\d| min)", text
    ):
        constraints["cap"] = int(m[2]) - int(m[1] in ("under", "below"))
    if m := re.search(r"(\d+) min", text):
        constraints["max_eta"] = int(m[1])
    if re.search(r"\b(spicy|teekha)\b", re.sub(MILD, "", text)):
        constraints["min_spice"] = 4
    return exclusions, constraints


def tighten(s, excluded, limits):
    p = s["profile"]
    if not s["cart"]:
        # Nothing is being edited, so a restated limit replaces the last request's.
        for k in limits:
            p.pop(k, None)
    p["allergens"] = sorted(set(p["allergens"] + excluded))
    for k, v in limits.items():
        if k == "request_diet":
            # A later message may narrow the diet, never widen it.
            strictness = ("nonveg", "eggetarian", "veg", "jain")
            p[k] = max(p.get(k, v), v, key=strictness.index)
        else:
            op = max if k == "min_spice" else min
            p[k] = op(p.get(k, v), v)
    s["quote"] = None
    return p


SETUP = {
    "SIGN_IN_REQUIRED": "Please sign in or create an account before I place this. "
    "Nothing has been ordered, and your bag stays as it is.",
    "ADDRESS_REQUIRED": "I need your delivery address before I place this. "
    "Nothing has been ordered, and your bag stays as it is.",
    "PREFERENCES_REQUIRED": "Please confirm your diet and allergies before I place "
    "this. Nothing has been ordered, and your bag stays as it is.",
}


def named_dish(text):
    """Find the longest catalog dish or known craving in the request."""
    words = re.sub(r"biryanis\b", "biryani", text)
    names = sorted({d["name"].lower() for d in dishes.values()}, key=len, reverse=True)
    cravings = (
        "chicken biryani",
        "paneer biryani",
        "egg fried rice",
        "prawn curry",
        "chinese",
        "dessert",
        "dosa",
        "pizza",
        "rice",
        "biryani",
        "paneer",
        "chicken",
        "chaat",
        "idli",
        "roll",
        "salad",
        "dal",
    )
    return next((n for n in [*names, *cravings] if n in words), "")


async def chat(app, token, turn, emit=lambda *_: None, lease=None, checkpoint=None):
    scope = dict(lease=lease, approved=None, version=None, readonly=turn.readonly)
    if turn.web or turn.readonly:
        # Older servers understand only suggest. Web sends both for safe upgrades.
        turn = turn.model_copy(update={"suggest": turn.readonly})
    raw = turn.text.lower().strip().rstrip(".!")
    text = match_text(raw)
    if text != raw and text in YES:
        text = raw  # Never turn disguised text into an approval.
    text = re.sub(
        r"\b(no|without|avoid|allergic to) ([a-z_]+) (?:and|or) ([a-z_]+)\b",
        r"\1 \2, no \3",
        text,
    )
    text = re.sub(r"\bbir(?:i)?y?ani(s?)\b", r"biryani\1", text)
    trace = []
    # A qualified yes is an edit, never an approval.
    if turn.web and re.search(EDIT, text):
        text = re.sub(r"^(?:yes|haan)[, ]+(?:but )?", "", text)
    if turn.web and text == "yes, order it":
        text = "yes"

    def reply(message, action="answer", **extra):
        return dict(message=message, action=action, trace=trace, **extra)

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://twiggy.internal",
        headers={
            "Authorization": "Bearer " + token,
            "Accept": "application/json, text/event-stream",
        },
    ) as client:

        async def invoke(name, **args):
            response = await client.post(
                "/mcp",
                json={
                    "jsonrpc": "2.0",
                    "id": len(trace) + 1,
                    "method": "tools/call",
                    "params": {"name": name, "arguments": args},
                },
            )
            res = response.json().get("result", {})
            if res.get("isError") or not res.get("content"):
                raise HTTPException(502, "Tool failed: " + name)
            value = res.get("structuredContent") or json.loads(
                res["content"][0]["text"]
            )
            return value

        async def call(name, **args):
            started = time.monotonic()
            index = len(trace) + 1
            emit("tool-start", dict(call=index, tool=name))
            marker = delegation.set(scope)
            outcome = "error"
            try:
                value = await invoke(name, **args)
                outcome = value.get("code", value.get("count", "ok"))
                if "version" in value:
                    scope["version"] = value["version"]
                    scope["has_lines"] = bool(value.get("lines"))
                return value
            finally:
                delegation.reset(marker)
                event = dict(
                    tool=name,
                    ms=round((time.monotonic() - started) * 1000),
                    outcome=outcome,
                )
                trace.append(event)
                emit("tool-end", dict(call=index, **event))

        async def review(prefix=""):
            if prefix:
                emit("text-delta", {"text": prefix})
            q = await call("preview_order")
            if "code" in q:
                return reply(
                    prefix
                    + q["code"].replace("_", " ").capitalize()
                    + ". Please review your bag.",
                    "blocked",
                )
            return show(q, prefix)

        def show(q, prefix=""):
            count = len(q.get("kitchens", []))
            split = (
                f" from {count} kitchens, arriving as separate deliveries"
                if count > 1
                else ""
            )
            return reply(
                prefix
                + f"Your bag comes to ₹{q['total']:,}{split}. Review it and say yes to place this simulated order.",
                "preview",
                quote=q,
            )

        def receipt(order):
            if "code" in order:
                return reply(
                    "This preview is no longer valid. Please review your bag again.",
                    "blocked",
                )
            if also := order.get("also"):
                parts = [*also, dict(order, restaurant=order["lines"][0]["restaurant"])]
                times = ", ".join(
                    f"{p['restaurant']} in about {p['eta']} minutes" for p in parts
                )
                return reply(
                    f"Placed {len(parts)} orders. {times}.", "placed", order=order
                )
            return reply(
                f"Order placed! Estimated arrival in {order['eta']} minutes.",
                "placed",
                order=order,
            )

        if checkpoint:
            effect, result = checkpoint["effect"], checkpoint["result"]
            if effect == "place_order":
                return receipt(
                    {k: v for k, v in result.items() if k in out.Order.model_fields}
                )
            if effect == "preview_order" and "code" not in result:
                return show(result)
            if effect != "decision":
                return reply(
                    "Check your current bag before continuing. I haven't repeated the change.",
                    "clarify",
                )

        if turn.web and turn.reply_to:
            shown = await asyncio.to_thread(
                history, token, turn.conversation_id, turn.reply_to
            )
            planned = shown[0].get("plan") if shown else None
            clash = shown[0].get("clash") if shown else None
            if clash and text in extras.BOTH | extras.FRESH:
                problem = await extras.settle(call, clash, text in extras.BOTH, reply)
                return problem or await review(f"Added from {clash['restaurant']}. ")
            if planned and refuses(text):
                return reply("No problem. Your bag is unchanged.")
            # Yes to a plan fills the bag. Ordering it still needs its own yes.
            if planned and text in extras.ACCEPT | extras.REPLACE:
                problem = await extras.accept(
                    call, planned, text in extras.REPLACE, reply
                )
                return problem or await review("Added the whole meal. ")

        if not turn.suggest and (text in YES or refuses(text)):
            decline = refuses(text)
            decision = (
                checkpoint["result"]
                if checkpoint
                else await asyncio.to_thread(approve, token, turn, lease, decline)
            )
            if decline:
                return reply("I've stopped checkout. Your bag is unchanged.")
            if not decision:
                return reply(
                    "Please review a fresh preview before confirming.", "clarify"
                )
            if "setup" in decision:
                return reply(SETUP[decision["setup"]], "setup", setup=decision["setup"])
            if "again" in decision:
                q = decision["again"]
                return reply(
                    f"That's ₹{q['total']:,}, above ₹2,000. Please say yes a second time to confirm this amount.",
                    "again",
                    quote=q,
                )
            scope["approved"] = decision["approved"]
            return receipt(
                await call(
                    "place_order",
                    confirmation_id=scope["approved"],
                    acknowledge_high_value=decision["high"],
                )
            )

        if not turn.suggest:
            if text in REVIEW:
                return await review()
            if text in {
                "track",
                "track order",
                "where is my order",
                "where is my order?",
            }:
                order = await call("track_order", order_id=turn.order_id or "")
                if "code" in order:
                    return reply("No matching order.")
                return reply(
                    "Your order is " + order["status"].replace("_", " ").lower() + ".",
                    "tracking",
                    order=order,
                )
            if SWAP.search(text) or turn.choice_id:
                focus = turn.focus
                expected = None
                if turn.choice_id:
                    records = await asyncio.to_thread(
                        history, token, turn.conversation_id, turn.choice_id
                    )
                    choice = records[0].get("choice") if records else None
                    if not choice or turn.focus not in choice["ids"]:
                        return reply(
                            "Which item in your current bag should I change?", "clarify"
                        )
                    expected = choice["version"]
                    text = "swap it for something less spicy"
                changed = await replace(call, text, focus, reply, extract, expected)
                if isinstance(changed, dict):
                    return changed
                return await review(changed)
            if text in {
                "add that",
                "add it",
                "add this",
                "order that",
                "order this",
                "order it for me",
            }:
                if not turn.focus:
                    return reply("Which dish should I add?", "clarify")
                await call("view_cart")
                added = await call("add_to_cart", dish_id=turn.focus)
                if added.get("code") == "DIFFERENT_RESTAURANT":
                    return await extras.clash(call, turn.focus, 1, reply)
                if "code" in added:
                    return reply(
                        "I couldn't add that dish. Check your bag and preferences.",
                        "blocked",
                    )
                return await review()

        if turn.web and re.match(r"^(?:yes|haan|confirm)\b", text):
            return reply(
                "Please review your bag and reply with just yes to confirm.", "clarify"
            )
        if turn.web and not turn.readonly:
            if extras.SPENT.search(text):
                return await extras.spending(call, reply)
            if extras.CHEAPER.search(text):
                return await extras.cheaper(call, text, turn.focus, reply, named_dish)
            if size := extras.party(text, COUNT, number):
                return await extras.meal(
                    call,
                    text,
                    size,
                    reply,
                    dict(
                        extract=extract,
                        find=named_dish,
                        number=number,
                        count=COUNT,
                        mild=MILD,
                    ),
                )
        if turn.suggest or (turn.web and not COMMAND.search(text)):
            if turn.web and re.search(EDIT, text) and not turn.focus:
                current = await call("view_cart")
                if len(current["lines"]) != 1:
                    return reply("Which dish would you like to change?", "clarify")
            answer = await respond(
                call,
                token,
                text,
                turn.focus,
                reply,
                dict(
                    extract=extract,
                    interpret=interpret,
                    find=named_dish,
                    number=number,
                    count=COUNT,
                    mild=MILD,
                    readonly=turn.readonly,
                    lease=lease,
                ),
            )
            if (
                turn.web
                and answer["action"] == "edit"
                and any(
                    e["tool"] in {"add_to_cart", "update_cart_item"}
                    and e["outcome"] == "ok"
                    for e in trace
                )
            ):
                if scope.get("has_lines"):
                    return await review(answer["message"] + " ")
            return answer

        if text in {"suggest", "suggestions", "recommend", "what should i eat"}:
            options = await call("get_suggestions")
            names = ", ".join(
                d["name"] + " (" + d["id"] + ")" for d in options["dishes"][:3]
            )
            return reply(
                options["reason"]
                + ". "
                + (names or "No matches for this meal slot.")
                + " Search by ID to add.",
                "suggest",
            )
        if text in {"usual", "my usual", "something nice"}:
            previous = await call("get_usual")
            if previous["dishes"]:
                d = previous["dishes"][0]
                return reply(
                    f"You’ve ordered {d['name']} at {d['restaurant']}. It's ₹{d['price']} now. Search {d['id']} to add it.",
                    "suggest",
                )
            return reply(
                "What sounds good — dosa, biryani or something sweet?", "clarify"
            )
        excluded, limits = extract(text)
        inferred = await interpret(text)
        if inferred:
            # The rules can read an edit. The model never sees the cart.
            if inferred.clarify and not re.search(EDIT, text):
                await asyncio.to_thread(
                    transact, token, lambda s: s.update(quote=None), lease=lease
                )
                return reply(
                    "Please clarify the dish and restrictions before I change the cart.",
                    "clarify",
                )
            try:
                excluded.extend(normalize(inferred.exclude))
            except ValueError:
                await asyncio.to_thread(
                    transact, token, lambda s: s.update(quote=None), lease=lease
                )
                return reply(
                    "I can’t verify that exclusion from this catalog.", "clarify"
                )
            if inferred.max_total is not None:
                limits["cap"] = min(limits.get("cap", 999999), inferred.max_total)
            if inferred.max_minutes:
                limits["max_eta"] = min(
                    limits.get("max_eta", 999), inferred.max_minutes
                )
            if inferred.diet in ("veg", "jain", "eggetarian"):
                limits.setdefault("request_diet", inferred.diet)
            if inferred.spice == "spicy":
                limits.setdefault("min_spice", 4)

        def constrain(s):
            profile = tighten(s, excluded, limits)
            return profile, s["version"]

        profile, scope["version"] = await asyncio.to_thread(
            transact, token, constrain, lease=lease
        )
        if (
            re.search(
                r"allerg|\b(without|avoid|no|bina) |\b(nahi|mat)\b",
                re.sub(MILD, "", text),
            )
            and not excluded
            and "bina pyaaz lahsun" not in text
        ):
            return reply(
                "Which ingredient should I exclude? Please check missing allergen data with the kitchen.",
                "clarify",
            )
        if re.search(EDIT, text):
            current = await call("view_cart")
            if len(current["lines"]) != 1 or "swap" in text:
                return reply("Which dish would you like to change?", "clarify")
            line = current["lines"][0]
            match = re.search(rf"make it {COUNT}\b", text)
            if not match and "ek aur" not in text:
                return reply("How many portions, between 1 and 20?", "clarify")
            qty = number(match[1]) if match else line["quantity"] + 1
            if not 1 <= qty <= 20:
                return reply("Please choose a quantity between 1 and 20.", "clarify")
            result = await call("update_cart_item", dish_id=line["id"], quantity=qty)
        else:
            names = {
                r["name"].lower()
                for r in restaurants.values()
                if r["city"] == profile["city"]
            }
            venue = next(
                (n for n in names if re.search(r"\b" + re.escape(n) + r"\b", text)),
                None,
            )
            if "from " in text and not venue:
                return reply(
                    "I can’t match that restaurant in your city. Which venue did you mean?",
                    "clarify",
                )
            query = venue or named_dish(text)
            if "meetha" in text:
                query = "dessert"
            if not query and inferred:
                query = inferred.dish
            if not query and not re.search(
                r"\b(lunch|dinner|breakfast|jain|veg|vegetarian|food|spicy|teekha)\b",
                text,
            ):
                return reply(
                    "What sounds good — dosa, biryani or something sweet?",
                    "clarify",
                )
            qty = 2 if "for two" in text else inferred.quantity if inferred else 1
            if m := re.search(
                rf"\b{COUNT} (?:plates? )?"
                r"(?:paneer|chicken|masala|dosa|biryani|egg|rice|idli|roll|dal)",
                text,
            ):
                qty = number(m[1])
            # "order 12 kadai paneer", "get 3 x dosa": a count right after the verb.
            # A larger number there is more likely a price, so leave it alone.
            elif (
                m := re.search(
                    rf"\b(?:order|add|get|send|want)\s+{COUNT}\b(?!\s*(?:rs|₹|rupees?)\b)",
                    text,
                )
                or re.search(rf"\b{COUNT}\s*(?:x|×|plates?)\s", text)
            ) and 1 <= number(m[1]) <= 20:
                qty = number(m[1])
            if not 1 <= qty <= 20:
                return reply("How many portions, between 1 and 20?", "clarify")
            found = await call(
                "search_restaurants",
                query=query,
                max_price=profile.get("cap", 999999) // qty,
                spice_max=2 if re.search("light|halka|" + MILD, text) else 5,
                sort_by="price"
                if "sasta" in text
                else "eta"
                if "jaldi" in text
                else "rating",
            )
            if not found["dishes"]:
                other = await call("search_restaurants", limit=1)

                def forget(s):
                    if not s["cart"]:
                        release(s["profile"])

                # A failed search must not restrict the next, unrelated one.
                await asyncio.to_thread(transact, token, forget, lease=lease)
                suggestion = (
                    " Try " + other["dishes"][0]["name"] + " instead?"
                    if other["dishes"]
                    else ""
                )
                return reply(
                    "Nothing matches your request and current restrictions here."
                    + suggestion,
                    "no_match",
                )
            result = await call(
                "add_to_cart", dish_id=found["dishes"][0]["id"], quantity=qty
            )
        if turn.web and result.get("code") == "DIFFERENT_RESTAURANT":
            return await extras.clash(call, found["dishes"][0]["id"], qty, reply)
        if "code" in result:
            return reply(result["code"].replace("_", " ").capitalize(), "blocked")
        prefix = (
            "Quantity updated. "
            if re.search(EDIT, text)
            else f"Added {qty} × {found['dishes'][0]['name']}. "
        )
        return await review(prefix)
