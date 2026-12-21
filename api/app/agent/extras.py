"""Meal plans, price comparison and spending in Genie. None of these can order."""

import re

from ..catalog import dishes
from ..policy import normalize
from .table import LISTED, option, plain, short

ACCEPT = {
    "yes", "haan", "haan ji", "add it", "add this", "add that", "add this meal",
    "add it to my bag",
}  # fmt: skip
BOTH = {
    "order from both", "from both", "both", "add it too", "add it as well", "dono",
    "dono se", "dono se mangao",
}  # fmt: skip
FRESH = {"start a new bag", "new bag", "start again"}
REPLACE = {"replace my bag", "replace my bag with this", "clear my bag and add this"}
SPENT = re.compile(
    r"\bhow much (?:have|did|do) i spen[dt]\b|\bmy (?:food )?spending\b"
    r"|\bspent (?:this|so far)\b|\bkitna\b.*\bkharc"
)
CHEAPER = re.compile(
    r"\bcompare\b|\bbest price\b|\bsame dish\b.*\b(?:cheaper|less)\b"
    r"|\bcheaper\b.*\b(?:elsewhere|anywhere|somewhere|other)\b"
    r"|\b(?:elsewhere|anywhere|somewhere)\b.*\bcheaper\b"
    r"|\bkahin?\b.*\bsasta\b|\bsasta\b.*\bkahin?\b"
)
# Kitchens publish none of these, so a plan must not pretend to honour them.
UNLISTED = re.compile(r"\b(halal|kosher|keto|diabetic|low[ -]carb|high[ -]protein|satvik|sattvic)\b")
DIETS = {"veg": "veg", "vegetarian": "veg", "vegan": "veg", "jain": "jain", "eggetarian": "eggetarian"}
# Words that end a list such as “no nuts, dairy, under 1500”.
ENDS = set(
    "under below within max up budget ek one do two teen three char chaar four paanch "
    "five six seven eight nine ten veg vegetarian jain eggetarian non make with for in "
    "everyone rest others all please spicy mild light and or the from dinner lunch".split()
)
FILLER = set("a an has have is are with one the severe bad food some any se he she".split())


def allergens(text):
    """Return known allergens and any word that could be an unknown one."""
    text = re.sub(r"\btree nuts?\b", "tree_nut", text)
    known, unknown = [], []

    def take(word):
        try:
            known.extend(normalize([word]))
            return True
        except ValueError:
            unknown.append(word)
            return False

    for m in re.finditer(r"\b(?:no|without|avoid|bina|allergic to)\s", text):
        joined = True
        for word in re.findall(r"[a-z_]+|\d+|[^\w\s]", text[m.end() :]):
            if word in (",", "and", "or", "&", "any"):
                joined = True
                continue
            if not joined or not word.isidentifier() or word in ENDS:
                break
            if word in {"more", "rush", "problem", "issue", "hurry"}:
                break
            if not take(word):
                break
            joined = False
    for m in re.finditer(
        r"((?:[a-z_]+(?:,? and |,? or |, ))*[a-z_]+)"
        r"(?: se allerg(?:y|ic)|[ -](?:allerg(?:y|ies)|free|nahi|mat))\b",
        text,
    ):
        for word in re.findall(r"[a-z_]+", m[1]):
            if word not in FILLER | ENDS | {"feel", "no", "guest", "people", "log", "hai"}:
                take(word)
    if "allerg" in text and not known and not unknown:
        unknown.append("")
    return sorted(set(known)), unknown


def party(text, count, number):
    """How many people a message is planning for, or None."""
    m = re.search(
        rf"\b{count} (?:people|persons|of us|friends|guests|adults|log|logon)\b"
        rf"|\b(?:family|party|group|table) of {count}\b"
        rf"|\b(?:we are|we['’]re|there are|hum) {count}\b(?! ?(?:min|hours))",
        text,
    )
    if m:
        size = number(next(g for g in m.groups() if g))
        if "friends" in m[0] and re.search(
            r"\b(?:me and|and me|aur main|main aur)\b|\bfriends (?:are )?(?:coming|visiting)\b",
            text,
        ):
            size += 1
        return size if size > 1 else None
    m = re.search(
        rf"\b(?:feed|(?:dinner|lunch|breakfast|meal|food) for) {count}\b"
        r"(?! ?(?:rs|rupees|min|people))",
        text,
    )
    size = number(m[1]) if m else 0
    return size if 2 <= size <= 20 else None


def guests(text, size, count, number):
    """Split the party by diet. Returns None when the numbers don’t add up."""
    pattern = (
        rf"\b{count} (?:(?:are|is|of|us|them|people|guests|friends|log) )*"
        r"(?:pure |strict |strictly )?(non-veg|vegetarian|vegan|veg|jain|eggetarian)s?\b"
    )
    split = [(number(m[1]), m[2]) for m in re.finditer(pattern, text)]
    # “2 jain, rest veg”, or simply “veg dinner for 4”.
    rest = re.search(
        r"(?<!non-)\b(vegetarian|vegan|veg|jain|eggetarian)s?\b", re.sub(pattern, "", text)
    )
    if sum(n for n, _ in split) > size:
        return None
    left = size - sum(n for n, _ in split)
    split.append((left, rest[1] if rest else "non-veg"))
    result, seen = [], {}
    for n, word in split:
        diet = DIETS.get(word, "nonveg")
        for _ in range(n):
            seen[diet] = seen.get(diet, 0) + 1
            title = "Guest" if diet == "nonveg" else diet.capitalize() + " guest"
            result.append(dict(name=f"{title} {seen[diet]}", diet=diet))
    return result


async def meal(call, text, size, reply, parse):
    if size > 20:
        return reply("I can plan one meal for 2 to 20 people.", "clarify")
    text = re.sub(r"(?<=\d),(?=\d{3}\b)", "", plain(text))
    text = re.sub(r"\bveggies?\b", "veg", text)
    text = re.sub(r"\beggless\b", "no egg", text)
    text = re.sub(r"\b(?:no meat|meatless|meat[ -]free)\b", "eggetarian", text)
    if m := UNLISTED.search(text):
        return reply(
            f"Kitchens here don’t say whether a dish is {m[1]}, so I can’t plan for "
            "that. Ask the kitchen, or tell me what to leave out.",
            "clarify",
        )
    people = guests(text, size, parse["count"], parse["number"])
    if people is None:
        return reply(
            f"Those diets add up to more than {size} people. How many are eating?",
            "clarify",
        )
    text = re.sub(r"(\d+) se zyada (?:nahi|mat)\b", r" max \1 ", text)
    calm = re.sub(r"(?:zyada )?(?:teekha|spicy) (?:nahi|mat)\b", " mild ", text)
    calm = re.sub(parse["mild"], " mild ", calm)
    avoid, unknown = allergens(calm)
    if unknown:
        return reply(
            f"I can only leave out what kitchens list: {LISTED}. "
            "Which of those should this meal avoid?",
            "clarify",
        )
    if "vegan" in text:
        avoid = sorted({*avoid, "dairy", "egg"})
    _, limits = parse["extract"](calm)
    cap = limits.get("cap")
    if m := re.search(r"\bbudget (?:of |is )?(?:rs\.?|₹)?\s*(\d+)", text):
        cap = cap or int(m[1])
    if m := re.search(r"(\d+) ?(?:rs |rupees )?(?:each|per (?:person|head))\b", text):
        cap = (cap or int(m[1])) * size
    craving = re.sub(r"\b(?:no|without|bina|avoid|allergic to) [a-z_]+", "", calm)
    # Food is shared, so one person’s allergy keeps it out of every dish.
    args = dict(people=[dict(p, allergens=avoid) for p in people])
    if cap:
        args["max_total"] = cap
    if limits.get("max_eta"):
        args["max_minutes"] = limits["max_eta"]
    if limits.get("min_spice"):
        args["spice_min"] = limits["min_spice"]
    elif re.search(r"\b(?:mild|light|halka)\b", calm):
        args["spice_max"] = 2
    query = parse["find"](craving)
    if query:
        args["query"] = query
    found = await call("plan_meal", **args)
    if "code" in found:
        if found.get("cheapest"):
            return reply(
                f"One kitchen can feed all {size} of you, but from "
                f"₹{found['cheapest']:,}. Raise the budget and I’ll plan it.",
                "no_match",
            )
        return reply(
            f"No single kitchen nearby has a dish for all {size} of you. "
            "Which part could change?",
            "no_match",
        )
    counts = {}
    for i in found["items"]:
        name = short(i["dish"]).lower()
        counts[name] = counts.get(name, 0) + i["quantity"]
    names = ", ".join(f"{n} × {name}" for name, n in counts.items())
    message = (
        f"A meal for {size} from {found['restaurant']}: {names}. That’s "
        f"₹{found['total']:,}, about ₹{found['per_person']:,} each, "
        f"here in about {found['eta']} minutes."
    )
    if query and not any(
        query in (i["dish"]["name"] + i["dish"]["cuisine"]).lower()
        for i in found["items"]
    ):
        message += f" I couldn’t fit {query} in for this group."
    if avoid:
        words = " or ".join(a.replace("_", " ") for a in avoid)
        message += f" Nothing here lists {words}."
        if found["unlisted"]:
            message += " Some dishes list no allergens at all, so ask the kitchen."
    return reply(
        message + " Shall I add it to your bag?",
        "plan",
        plan=dict(found, size=size, avoid=avoid),
    )


async def accept(call, planned, replace, reply):
    """Fill the bag with a plan in one step. Returns a reply only on a problem."""
    basket = await call("view_cart")
    if basket["lines"] and not replace:
        return reply(
            f"Your bag already has {short(basket['lines'][0]).lower()} from "
            f"{basket['lines'][0]['restaurant']}. "
            "Say “replace my bag” to swap it for this meal.",
            "plan",
            plan=dict(planned, replaces=True),
        )
    result = await call(
        "fill_cart",
        items=[
            dict(dish_id=i["dish"]["id"], quantity=i["quantity"])
            for i in planned["items"]
        ],
        replace_bag=replace,
    )
    if "code" in result:
        return reply(
            "Something in that meal is no longer available to you. "
            "Your bag is unchanged. Ask me to plan it again.",
            "blocked",
        )
    return None


async def clash(call, dish_id, quantity, reply):
    """A dish from another kitchen. Ask, because it means a second delivery."""
    names = [k["restaurant"] for k in (await call("view_cart"))["kitchens"]]
    d = dishes[dish_id.upper()]
    return reply(
        f"{short(d)} comes from {d['restaurant']}, and your bag is from "
        f"{' and '.join(names)}. Say “order from both” to get separate deliveries "
        "with one confirmation, or “start a new bag”.",
        "clarify",
        clash=dict(dish_id=d["id"], quantity=quantity, restaurant=d["restaurant"]),
    )


async def settle(call, clash, both, reply):
    """Act on the answer to a clash. Returns a reply only on a problem."""
    item = dict(dish_id=clash["dish_id"], quantity=clash["quantity"])
    if both:
        result = await call("add_to_cart", **item, separate_kitchen=True)
    else:
        result = await call("fill_cart", items=[item], replace_bag=True)
    if result.get("code") == "TOO_MANY_KITCHENS":
        return reply("A bag can hold up to 3 kitchens. Yours is unchanged.", "blocked")
    if "code" in result:
        return reply(
            "I couldn’t add that within your limits. Your bag is unchanged.", "blocked"
        )
    return None


async def spending(call, reply):
    s = await call("get_spending")
    if not s["orders"]:
        return reply(f"You haven’t spent anything in {s['month']} yet.")
    plural = "" if s["orders"] == 1 else "s"
    message = (
        f"You’ve spent ₹{s['total']:,} in {s['month']} on {s['orders']} order{plural}, "
        f"about ₹{s['average']:,} each."
    )
    if s["over_budget"]:
        message += (
            f" {s['over_budget']} went above your usual ₹{s['budget']:,} budget."
        )
    if s["top_dish"]:
        message += f" Your most ordered dish is {s['top_dish'].lower()}."
    return reply(message)


async def cheaper(call, text, focus, reply, find):
    target = focus.upper() if focus and focus.upper() in dishes else None
    # “Prices” contains “rice”.
    named = find(re.sub(r"\bprices?\b", "", text))
    if named:
        rows = (await call("search_restaurants", query=named, limit=1))["dishes"]
        target = rows[0]["id"] if rows else None
    elif not target:
        lines = (await call("view_cart"))["lines"]
        if len(lines) > 1:
            return reply("Which dish should I compare?", "clarify")
        target = lines[0]["id"] if lines else None
    if not target:
        return reply("Which dish should I compare?", "clarify")
    found = await call("compare_prices", dish_id=target)
    d, others = found["dish"], found["others"]
    if not found["saving"]:
        where = (
            f"I checked {found['compared']} other kitchen"
            + ("" if found["compared"] == 1 else "s")
            if others
            else "No other open kitchen near you makes it in this size"
        )
        return reply(
            f"₹{d['price']} at {d['restaurant']} is the lowest price I can find "
            f"for {d['name']}. {where}."
        )

    def row(o):
        gap = d["price"] - o["price"]
        note = "Where you started" if o is d else f"₹{gap} less" if gap > 0 else "Same dish"
        return dict(option([], o), why=note)

    best = others[0]
    return reply(
        f"Yes. {best['restaurant']} has {d['name']} for ₹{best['price']}, "
        f"₹{found['saving']} less than {d['restaurant']}, "
        f"here in about {best['eta']} minutes.",
        "suggest",
        table=dict(pick=row(best), others=[row(d), *map(row, others[1:2])], asks=[]),
    )
