"""Genie's table for the web app: suggest dishes and answer each part of a request.

Suggestions never change the cart. Edits happen only on an explicit instruction,
and nothing here can place an order.
"""

import asyncio
import re

from ..cart import release
from ..catalog import dishes, nearby, restaurants
from ..db import transact
from ..policy import normalize, violations

HEAT = ["No heat", "Mild", "Gentle heat", "Medium", "Spicy", "Very spicy"]
# Some allergens never appear in the catalog, so their absence proves nothing.
TRACKED = {a for d in dishes.values() for a in d["allergens"]}
VENUES = sorted(
    {r["name"].lower() for r in restaurants.values()}, key=len, reverse=True
)
CUISINES = sorted({r["cuisine"].lower() for r in restaurants.values()})
WORDS = (
    "pav bhaji,vada pav,gulab jamun,bhel puri,pani puri,fried rice,noodles,thali,"
    "brownie,upma,vada,dabeli,manchurian,khichdi,custard,rasmalai,paratha,chole,"
    "mutton,crab,prawn,fish,egg,quinoa,burger,sushi,pasta,momo,samosa,sandwich,"
    "soup,ice cream"
).split(",")
HUNDREDS = {"ek": 1, "do": 2, "teen": 3, "char": 4, "chaar": 4, "paanch": 5}
LISTED = "peanut, tree nut, dairy, gluten, egg, soy, shellfish and fish"
PROBLEMS = {
    "DIFFERENT_RESTAURANT": "That’s from another kitchen, so I’ve left your bag as it was.",
    "OVER_LIMIT": "That would go past the limit set for this bag.",
    "INVALID_QUANTITY": "A bag holds 1 to 20 of each dish.",
    "BLOCKED": "That one clashes with your saved preferences, so I’ve left it out.",
    "NOT_FOUND": "I couldn’t find that dish in your bag.",
}


def plain(text):
    """Turn Hinglish amounts into the form the shared parser reads."""
    text = re.sub(
        r"\b(" + "|".join(HUNDREDS) + r") sau\b",
        lambda m: str(HUNDREDS[m[1]] * 100),
        text,
    )
    text = re.sub(
        r"(?:rs\.?|₹)?\s*(\d+) (?:rupees )?(?:se kam|ke andar|ke neeche)",
        r" under \1",
        text,
    )
    text = re.sub(
        r"(?:rs\.?|₹)?\s*(\d+) (?:rupees )?se (?:zyada|jyada|upar) (?:nahi|mat)\b",
        r" max \1",
        text,
    )
    return re.sub(r"\bnon[ -]?veg(?:etarian)?\b", "non-veg", text)


def short(dish):
    name = re.sub(r"\s*\(.*\)", "", dish["name"])
    return name[0] + name[1:].lower()


def subject(text, known):
    return known or next(
        (w for w in [*CUISINES, *WORDS] if re.search(rf"\b{w}(?:e?s)?\b", text)), ""
    )


def read(text, excluded, limits, query, saved, venue=""):
    """List the separate things being asked for, in the order they are shown."""
    asks = []

    def ask(kind, label, value=None):
        asks.append(dict(kind=kind, label=label, value=value))

    if "min_spice" in limits:
        ask("heat", "Spicy")
    elif re.search(
        r"\b(light|halka|mild|kam teekha|(?:not|less) (?:too )?spicy)\b", text
    ):
        ask("light", "Light")
    diet = limits.get("request_diet")
    if diet == "jain":
        ask("jain", "Jain")
    elif "non-veg" in text:
        ask("nonveg", "Non-veg")
    elif diet == "eggetarian":
        ask("eggs", "No meat or fish")
    elif diet:
        ask("veg", "Vegetarian")
    if query in ("", "dessert", "desserts") and re.search(
        r"\b(meetha|sweet|desserts?)\b", text
    ):
        ask("sweet", "Something sweet")
    elif query:
        ask("dish", query[0].upper() + query[1:], query)
    elif re.search(r"\b(curry|rich)\b", text):
        ask("dish", "A rich curry", "north indian")
    if venue:
        ask("kitchen", "From " + venue.title(), venue)
    if cap := limits.get("cap"):
        under = re.search(r"\b(under|below)\b", text)
        ask("price", f"Under ₹{cap + 1}" if under else f"Up to ₹{cap}", cap)
    if minutes := limits.get("max_eta"):
        ask("time", f"In {minutes} minutes", minutes)
    for name in dict.fromkeys([*excluded, *saved]):
        words = name.replace("_", " ")
        ask("no", "No " + words + ("s" if words.endswith("nut") else ""), name)
    return asks


def judge(ask, d):
    """Met, missed, blocked or honestly unknown."""
    kind, value, veg = ask["kind"], ask["value"], d["veg_type"]
    if kind == "no":
        words = value.replace("_", " ")
        if value in d["allergens"]:
            return "blocked", "Lists " + words
        if not d["allergens"] or value not in TRACKED:
            return "unknown", "Not listed. Ask them"
        return "ok", "Not on its list"
    if kind == "heat":
        met, note = d["spice_level"] >= 4, f"{d['spice_level']} out of 5"
    elif kind == "light":
        met = d["spice_level"] < 2 and d["cuisine"] != "Desserts"
        note = HEAT[d["spice_level"]]
    elif kind == "veg":
        met = veg == "veg"
        note = {"veg": "Yes", "egg": "Contains egg"}.get(veg, "It’s non-veg")
    elif kind == "eggs":
        met = veg != "nonveg"
        note = {"veg": "Vegetarian", "egg": "Contains egg"}.get(veg, "It’s non-veg")
    elif kind == "nonveg":
        met = veg == "nonveg"
        note = "Yes" if met else "It’s not meat or fish"
    elif kind == "jain":
        met = veg == "veg" and d["jain_friendly"]
        note = "Jain-friendly" if met else "Not marked Jain"
    elif kind == "sweet":
        met, note = d["cuisine"] == "Desserts", d["cuisine"]
    elif kind == "dish":
        met = value in (d["name"] + " " + d["cuisine"]).lower()
        note = d["cuisine"]
    elif kind == "kitchen":
        met, note = value == d["restaurant"].lower(), d["restaurant"]
    elif kind == "price":
        met, note = d["price"] <= value, f"₹{d['price']}"
    else:
        met, note = d["eta"] <= value, f"About {d['eta']}"
    return ("ok" if met else "miss"), note


def judged(asks, d):
    rows = []
    for a in asks:
        state, note = judge(a, d)
        rows.append(dict(kind=a["kind"], label=a["label"], state=state, note=note))
    return rows


def misses(match):
    return [m["kind"] for m in match if m["state"] in ("miss", "blocked")]


def option(asks, d):
    match = judged(asks, d)
    missed = misses(match)
    if missed:
        why = {
            "heat": "Milder than you asked",
            "light": "A little heavier",
            "price": "Over your budget",
            "time": "Later than you asked",
            "dish": "A different dish",
            "kitchen": "A different kitchen",
        }.get(missed[0], "Not quite what you asked")
    elif any(m["state"] == "unknown" for m in match):
        why = "Fits, allergens not listed"
    else:
        why = "Fits too" if asks else "Another idea"
    return dict(dish=d, match=match, why=why)


def distinct(rows, taken=()):
    """Drop repeats of the same dish from different kitchens."""
    seen, result = {short(d) for d in taken}, []
    for d in rows:
        if short(d) not in seen:
            seen.add(short(d))
            result.append(d)
    return result


def ranking(asks):
    def key(d):
        # Prefer a kitchen that has published its allergens when one is excluded.
        unknown = sum(judge(a, d)[0] == "unknown" for a in asks)
        return unknown, -d["rating"], d["eta"], d["id"]

    return key


def filters(asks, skip=None):
    args = dict(sort_by="rating", limit=50)
    for a in asks:
        if a["kind"] != skip:
            args |= {
                "price": dict(max_price=a["value"]),
                "time": dict(max_eta_minutes=a["value"]),
                "heat": dict(spice_min=4),
                "light": dict(spice_max=1),
                "veg": dict(diet="veg"),
                "jain": dict(diet="jain"),
                "eggs": dict(diet="eggetarian"),
                "sweet": dict(cuisine="Desserts"),
                "dish": dict(query=a["value"]),
            }.get(a["kind"], {})
    # One kitchen has at most 25 dishes, so its name alone finds them all.
    venue = next((a["value"] for a in asks if a["kind"] == "kitchen"), None)
    return args | (dict(query=venue) if venue else {})


async def suggest(call, asks):
    """Pick the best fit and up to two alternatives through the search tool."""

    async def search(skip=None):
        args = filters(asks, skip)
        found = await call("search_restaurants", **args)
        rows = list(found["dishes"])
        query = args.get("query")
        if query and found["count"] > len(rows):
            # Restaurant names match too, and can crowd out the dish itself.
            names = {d["name"] for d in dishes.values() if query in d["name"].lower()}
            for name in sorted(names, key=len)[:6]:
                more = await call("search_restaurants", **{**args, "query": name})
                rows += more["dishes"]
        return list({d["id"]: d for d in rows}.values())

    rank = ranking(asks)
    kinds = {a["kind"]: a["value"] for a in asks}
    fits = [d for d in await search() if not misses(judged(asks, d))]
    fits.sort(key=rank)
    pick = fits[:1]
    others = distinct(fits[1:], pick)[:2]
    for kind in ("time", "price", "heat"):
        if len(others) < 2 and kind in kinds:
            close = [d for d in await search(kind) if misses(judged(asks, d)) == [kind]]
            others += distinct(sorted(close, key=rank), [*pick, *others])[:1]
    if not pick and not others and "dish" in kinds:
        # Nothing by that name. Keep every other condition, including exclusions.
        rest = [a for a in asks if a["kind"] != "dish"]
        found = [d for d in await search("dish") if not misses(judged(rest, d))]
        if "curry" in kinds["dish"]:
            found = [d for d in found if d["cuisine"] == "North Indian"] or found
        others = distinct(sorted(found, key=ranking(rest)))[:2]
    return (pick[0] if pick else None), others


def left_out(asks, profile, menu):
    """Best nearby dish that met everything except an exclusion."""
    best = None
    unfiltered = dict(profile, allergens=[])
    for d in menu.values():
        if best and d["rating"] <= best["rating"]:
            continue
        if violations(unfiltered, d, restaurants[d["restaurant_id"]]):
            continue
        missed = misses(judged(asks, d))
        if missed and set(missed) == {"no"}:
            best = d
    return best


def forbidden(asks):
    """A craving that lists an exclusion wherever it is sold, even in other cities."""
    wanted = [a for a in asks if a["kind"] in ("dish", "no")]
    rows = [judged(wanted, d) for d in dishes.values()]
    named = [
        (d, match)
        for d, match in zip(dishes.values(), rows)
        if match and match[0]["kind"] == "dish" and match[0]["state"] == "ok"
    ]
    if named and all("no" in misses(match) for _, match in named):
        return named[0][0]
    return None


def total(basket):
    return f"That’s ₹{basket['total']:,}, about {basket['eta']} minutes away."


async def edit(call, text, focus, number, count):
    """Apply explicit changes such as “make it two, aur ek idli bhi”."""
    basket = await call("view_cart")
    lines = {d["id"]: d for d in basket["lines"]}
    current = focus or next(reversed(lines), None)
    first = next(iter(lines), current)
    if not first:
        return None
    venue = dishes[first]["restaurant_id"]
    venues = {d["restaurant_id"] for d in lines.values()} or {venue}
    changing = re.search(
        r"\bmake it\b|\bkar ?do\b|\bek aur\b(?! [a-z])|\bone more\b", text
    )
    if changing and dishes[current]["restaurant_id"] not in venues:
        d = dishes[current]
        return (
            f"{short(d)} comes from {d['restaurant']}, and your bag is from "
            f"{restaurants[venue]['name']}. "
            "Press Add to bag to order from both, or to start a new bag."
        )
    menu = [d for d in dishes.values() if d["restaurant_id"] in venues]
    done, problem = [], None
    # re.split returns captured groups, so the count must not capture here.
    counted = r"\baur\b(?= " + count.replace("(", "(?:", 1) + r"\b)"
    for part in re.split(r",|\band\b|" + counted, text):
        words = re.findall(r"[a-z]+", part)
        change = re.search(rf"\bmake it {count}\b|\b{count} kar ?do\b", part)
        more = re.search(r"\bek aur\b(?! [a-z])|\bone more\b(?! [a-z])", part)
        gone = re.search(r"\b(?:remove|hata ?(?:do|o)?)\b", part)
        extra = not re.search(r"\d+ ?min|under|below|₹|se kam|ke andar", part) and (
            re.search(rf"\b{count} (?:more |plates? )?([a-z]+)", part)
            or re.search(r"\badd (?:an? |the )?()([a-z]+)", part)
        )
        if gone:
            overlap = {
                k: sum(w in words for w in short(d).lower().split())
                for k, d in lines.items()
            }
            target = max(overlap, key=overlap.get, default=None)
            if not target or not overlap[target]:
                continue
            amount = 0
        elif change:
            target, amount = current, number(change[1] or change[2])
        elif more:
            target = current
            amount = lines.get(current, {}).get("quantity", 0) + 1
        elif extra:
            target = next(
                (d["id"] for d in menu if extra[2] in d["name"].lower().split()), None
            )
            if not target:
                continue
            amount = lines.get(target, {}).get("quantity", 0)
            amount += number(extra[1]) if extra[1] else 1
        else:
            continue
        if amount > 20 or (amount < 1 and not gone):
            problem = PROBLEMS["INVALID_QUANTITY"]
            continue
        tool = "update_cart_item" if target in lines else "add_to_cart"
        result = await call(tool, dish_id=target, quantity=amount)
        if "code" in result:
            problem = PROBLEMS.get(result["code"], "That didn’t go through.")
            continue
        basket, lines = result, {d["id"]: d for d in result["lines"]}
        name = short(dishes[target]).lower()
        done.append(f"no {name}" if gone else f"{amount} × {name}")
    if done:
        ending = total(basket) if basket["lines"] else "Your bag is empty now."
        return " ".join(filter(None, [f"Done: {', '.join(done)}.", ending, problem]))
    if problem or changing:
        return problem or "How many would you like, from 1 to 20?"
    return None


def refuses(text):
    """“Nahi” alone stops an order. Inside a longer request it limits something."""
    clear = (
        r"\b(no thanks|stop|don['’]t order|do not order|order mat|mat (?:order|kar))"
    )
    short_no = len(text.split()) <= 4 and re.search(r"\b(nahi|mat)\b", text)
    return text == "no" or bool(short_no or re.search(clear, text))


async def shortcut(call, text, reply, table):
    """Fixed phrases that need no search. Returns None for anything else."""
    if refuses(text):
        return reply("No problem. Nothing’s been ordered, and your bag is unchanged.")
    if re.search(r"^(?:yes|haan|confirm|place)\b|\border (?:kar|it|now)", text):
        basket = await call("view_cart")
        if not basket["lines"]:
            return reply("Your bag is empty, so there’s nothing to order yet.")
        return reply(
            f"I can’t place it from here. {total(basket)} "
            "Open your bag, check it, and confirm there."
        )
    if text in {"track", "track order", "where is my order"}:
        latest = await call("track_order")
        if "code" in latest:
            return reply("You haven’t ordered anything yet.")
        stage = latest["status"].replace("_", " ").lower()
        return reply(f"Your latest order is {stage}.")
    if text in {"usual", "my usual"}:
        rows = (await call("get_usual"))["dishes"]
        if not rows:
            return reply(
                "You don’t have a usual yet. Order something once and I’ll remember it."
            )
        d = rows[0]
        return reply(
            f"Your usual {short(d).lower()} is available, "
            f"₹{d['price']} at today’s price.",
            "suggest",
            table=table(d, rows[1:]),
        )
    if text in {"suggest", "suggestions", "recommend", "what should i eat"}:
        ideas = await call("get_suggestions")
        rows = distinct(ideas["dishes"])
        if not rows:
            return reply("Nothing suits this time of day nearby. What are you craving?")
        d = rows[0]
        return reply(
            f"{ideas['reason']}. How about {short(d).lower()} from {d['restaurant']}?",
            "suggest",
            table=table(d, rows[1:3]),
        )
    return None


async def respond(call, token, text, focus, reply, parse):
    """`parse` holds the shared parsers, so both chat modes read text the same way."""
    focus = focus.upper() if focus and focus.upper() in dishes else None

    def table(pick=None, others=(), asks=(), **extra):
        return dict(
            pick=option(asks, pick) if pick else None,
            others=[option(asks, d) for d in others],
            asks=[a["label"] for a in asks],
            **extra,
        )

    if quick := await shortcut(call, text, reply, table):
        return quick
    if not parse.get("readonly") and (
        message := await edit(call, text, focus, parse["number"], parse["count"])
    ):
        return reply(message, "edit")

    text = plain(text)
    excluded, limits = parse["extract"](text)
    inferred = await parse["interpret"](text)
    if inferred:
        try:
            excluded.extend(normalize(inferred.exclude))
        except ValueError:
            return reply(
                f"I can only leave out what kitchens list: {LISTED}.", "clarify"
            )
        if inferred.max_total is not None:
            limits["cap"] = min(limits.get("cap", 999999), inferred.max_total)
        if inferred.max_minutes:
            limits["max_eta"] = min(limits.get("max_eta", 999), inferred.max_minutes)
        if inferred.diet in ("veg", "jain", "eggetarian"):
            limits.setdefault("request_diet", inferred.diet)
        if inferred.spice == "spicy":
            limits.setdefault("min_spice", 4)
    # The model can tell “no rush” from “no nuts”. The rules have to ask.
    avoids = r"allerg|\b(without|avoid|bina) " + (
        "" if inferred else r"|\b(no |nahi|mat\b)"
    )
    if (
        re.search(avoids, re.sub(parse["mild"], "", text))
        and not excluded
        and "bina pyaaz lahsun" not in text
    ):
        return reply(
            f"I can only leave out what kitchens list: {LISTED}. "
            "Which of those should I avoid?",
            "clarify",
        )

    def remember(s):
        p = s["profile"]
        if not s["cart"]:
            # Limits from a finished request must not narrow this one.
            release(p)
        if set(excluded) - set(p["allergens"]):
            p["allergens"] = sorted({*p["allergens"], *excluded})
            s["quote"] = None
        return dict(p)

    profile = (
        await call("get_profile")
        if parse.get("readonly")
        else await asyncio.to_thread(
            transact, token, remember, lease=parse.get("lease")
        )
    )
    profile = {k: v for k, v in profile.items() if v is not None}
    # “No fish” names an exclusion, not a craving.
    craving = re.sub(r"\b(?:no|without|bina|avoid|allergic to) [a-z]+", "", text)
    venue = next((v for v in VENUES if re.search(rf"\b{v}\b", craving)), "")
    craving = craving.replace(venue, "") if venue else craving
    query = subject(craving, parse["find"](craving))
    wording = text.replace(venue, "") if venue else text
    wording = re.sub(r"\b(?:no|not|without) (?:sweets?|desserts?)\b", "", wording)
    if inferred:
        # “Anything but biryani” names a dish the rules would search for.
        query = inferred.dish.lower()
        if query in venue:
            query = ""
        if inferred.spice == "mild":
            wording += " mild"
    asks = read(wording, excluded, limits, query, profile["allergens"], venue)
    if not excluded and all(a["kind"] == "no" for a in asks):
        return reply(
            "I can work with that. Something light, something rich, or something sweet?",
            "clarify",
        )

    pick, others = await suggest(call, asks)
    address = await asyncio.to_thread(transact, token, lambda s: s["address"], False)
    dropped = left_out(asks, profile, nearby(address)[1])
    if not pick and not dropped:
        dropped = forbidden(asks)
    blocked = [
        m["note"][6:]
        for m in (judged(asks, dropped) if dropped else [])
        if m["state"] == "blocked"
    ]
    lists = " and ".join(blocked)
    note = (
        f"{short(dropped)} was left out because it lists {lists}." if dropped else None
    )
    if pick:
        message = (
            f"{short(pick)} from {pick['restaurant']}, ₹{pick['price']}, "
            f"here in about {pick['eta']} minutes."
        )
        unknown = [
            m["label"][3:] for m in judged(asks, pick) if m["state"] == "unknown"
        ]
        if unknown:
            gap = (
                "the kitchen hasn’t listed that"
                if pick["allergens"]
                else "the kitchen hasn’t listed any allergens"
            )
            message += (
                f" One thing to check: {gap}, "
                f"so please ask them about {' and '.join(unknown)}."
            )
        return reply(message, "suggest", table=table(pick, others, asks, left_out=note))

    name = next((a["label"].lower() for a in asks if a["kind"] == "dish"), None)
    if dropped and name:
        title = f"No {name} for you"
        why = f"It lists {lists}, so I’ve kept that off the table instead of guessing."
        message = f"I won’t suggest that one, because it lists {lists}."
        if others:
            message += " What’s on the table doesn’t, if you’d like something else."
        note = None
    elif others:
        title, why = (
            "Nothing fits all of that",
            "These come close, but not all the way.",
        )
        message = (
            "Nothing meets every part of that, so I’ve put the nearest on the table. "
            "You decide what can give."
        )
    else:
        title = "Nothing fits all of that"
        why = "No kitchen near you has it right now. Try dropping one of these."
        message = "I couldn’t find that nearby. Which part matters least?"
    return reply(
        message,
        "no_match",
        table=table(None, others, asks, title=title, why=why, left_out=note),
    )
