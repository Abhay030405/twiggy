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
from ..policy import ALIASES, normalize
from .provider import interpret
from .table import refuses, respond


class Turn(BaseModel):
    text: str = Field(min_length=1, max_length=500)
    turn_id: str = Field(
        default_factory=lambda: uuid.uuid4().hex, max_length=80, min_length=1
    )
    confirmation_id: str | None = None
    # The web app asks for suggestions to choose from. Without this flag Genie
    # fills the cart and quotes it, which headless clients and evaluations use.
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
    constraints = {}
    exclusions = []
    for value in [w for words in ALIASES.values() for w in words.split()] + [
        "nuts",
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


async def chat(app, token, turn):
    text = turn.text.lower().strip().rstrip(".!")
    text = re.sub(
        r"\b(no|without|avoid|allergic to) ([a-z_]+) (?:and|or) ([a-z_]+)\b",
        r"\1 \2, no \3",
        text,
    )
    text = re.sub(r"\bbir(?:i)?y?ani(s?)\b", r"biryani\1", text)
    trace = []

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

        async def call(name, **args):
            start = time.monotonic()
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
            trace.append(
                dict(
                    tool=name,
                    ms=round((time.monotonic() - start) * 1000),
                    outcome=value.get("code", value.get("count", "ok")),
                )
            )
            return value

        if turn.suggest:
            return await respond(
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
                ),
            )
        if text in {"yes", "haan", "haan ji", "confirm", "place it", "order kar do"}:

            def approve(s):
                q = s["quote"]
                if (
                    not q
                    or q["expires_at"] <= time.time()
                    or (
                        turn.confirmation_id
                        and q["confirmation_id"] != turn.confirmation_id
                    )
                ):
                    return None
                if q["requires_high_value_ack"] and (
                    "first_yes" not in q or q["first_yes"] == turn.turn_id
                ):
                    q["first_yes"] = turn.turn_id
                    return q["total"]
                return q["confirmation_id"]

            result = transact(token, approve)
            if not result:
                return reply("Please review a fresh quote first.", "clarify")
            if isinstance(result, int):
                return reply(
                    f"That’s ₹{result:,}. Please confirm this amount a second time.",
                    "again",
                )
            order = await call(
                "place_order", confirmation_id=result, acknowledge_high_value=True
            )
            if "code" in order:
                return reply(order["code"], "blocked")
            return reply(
                f"Order placed! Estimated arrival in {order['eta']} minutes.",
                "placed",
                order=order,
            )
        if refuses(text):
            transact(token, lambda s: s.update(quote=None))
            return reply("I’ve stopped checkout. Your cart is unchanged.")
        if text in {"track", "track order", "where is my order"}:
            order = await call("track_order")
            return reply(order.get("status", "No active order."))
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
        if text in {"preview", "checkout", "check out"}:
            result = await call("preview_order")
        else:
            excluded, limits = extract(text)
            inferred = await interpret(text)
            if inferred:
                # The rules can read an edit. The model never sees the cart.
                if inferred.clarify and not re.search(EDIT, text):
                    transact(token, lambda s: s.update(quote=None))
                    return reply(
                        "Please clarify the dish and restrictions before I change the cart.",
                        "clarify",
                    )
                try:
                    excluded.extend(normalize(inferred.exclude))
                except ValueError:
                    transact(token, lambda s: s.update(quote=None))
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
            profile = transact(token, lambda s: tighten(s, excluded, limits))
            if (
                re.search(r"allerg|\b(without|avoid|no|bina) |\b(nahi|mat)\b", re.sub(MILD, "", text))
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
                    return reply(
                        "Please choose a quantity between 1 and 20.", "clarify"
                    )
                result = await call(
                    "update_cart_item", dish_id=line["id"], quantity=qty
                )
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
                    transact(token, forget)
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
            if "code" not in result:
                result = await call("preview_order")
        if "code" in result:
            return reply(result["code"].replace("_", " ").capitalize(), "blocked")
        return reply(
            f"Your cart comes to ₹{result['total']:,}. Review the items and confirm to order.",
            "preview",
            quote=result,
        )
