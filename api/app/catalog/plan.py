"""Plan one meal for people with different diets, and compare prices.

Both only read the catalog. The host's saved profile applies to every dish, and
each person is only ever given a dish that fits them.
"""

import re

from ..cart import release
from ..policy import normalize, violations
from . import nearby, restaurants


SIDES = {"Jeera Rice"}


def base(dish):
    return re.sub(r"\s*\(.*\)", "", dish["name"])


def compare(profile, dish_id, address=None):
    """Find the same dish, in the same size, at other kitchens in the city."""
    _, dishes = nearby(address)
    dish = dishes.get(dish_id.upper())
    if not dish:
        return {"code": "NOT_FOUND"}
    profile = dict(profile)
    # Limits from the last request would hide kitchens worth comparing.
    release(profile)
    others = [
        d
        for d in dishes.values()
        if d["name"] == dish["name"]
        and d["restaurant_id"] != dish["restaurant_id"]
        and not violations(profile, d, restaurants[d["restaurant_id"]])
    ]
    others.sort(key=lambda d: (d["price"], d["eta"], d["id"]))
    return dict(
        dish=dish,
        others=others[:3],
        compared=len(others),
        saving=max(0, dish["price"] - others[0]["price"]) if others else 0,
    )


def choose(menu, people, budget, query):
    """Start everyone on their cheapest dish, then trade up while money lasts."""
    options = []
    for person in people:
        fits = [
            d
            for d in menu
            if not violations(person, d, restaurants[d["restaurant_id"]])
        ]
        wanted = [
            d for d in fits if query and query in (d["name"] + d["cuisine"]).lower()
        ]
        if not fits:
            return None
        options.append(wanted or fits)
    picks = [min(rows, key=lambda d: (d["price"], d["id"])) for rows in options]
    spent = sum(d["price"] for d in picks)
    if spent > budget:
        return dict(short=spent)
    for i, rows in enumerate(options):
        others = [base(d) for j, d in enumerate(picks) if j < i]

        def appeal(d):
            unlisted = bool(people[i]["allergens"]) and not d["allergens"]
            # A shared table is better with variety than with one top dish.
            return unlisted, 0.4 * others.count(base(d)) - d["rating"], d["price"]

        left = budget - spent + picks[i]["price"]
        best = min((d for d in rows if d["price"] <= left), key=appeal)
        spent += best["price"] - picks[i]["price"]
        picks[i] = best
    return dict(picks=picks, total=spent)


def plan(
    profile,
    people,
    query="",
    budget=999999,
    minutes=999,
    spice=(0, 5),
    address=None,
):
    _, dishes = nearby(address)
    host = dict(profile)
    release(host)
    query = query.strip().lower()
    guests = []
    try:
        for i, person in enumerate(people, 1):
            own = dict(name=person.name or f"Guest {i}", diet=person.diet)
            guests.append(
                dict(own, allergens=normalize(person.allergens), city=host["city"])
            )
    except ValueError:
        return {"code": "UNKNOWN_ALLERGEN"}
    menus = {}
    for d in dishes.values():
        venue = restaurants[d["restaurant_id"]]
        if (
            d["eta"] <= minutes
            and spice[0] <= d["spice_level"] <= spice[1]
            # A plate of sweets or plain rice is not dinner, unless that is the request.
            and (
                (query and query in (d["name"] + d["cuisine"]).lower())
                or (d["cuisine"] != "Desserts" and base(d) not in SIDES)
            )
            and not violations(host, d, venue)
        ):
            menus.setdefault(venue["id"], []).append(d)
    cautious = any(g["allergens"] for g in guests) or bool(host["allergens"])
    best, cheapest = None, None
    for venue, menu in menus.items():
        found = choose(menu, guests, budget, query)
        if not found:
            continue
        if "short" in found:
            cheapest = min(cheapest or found["short"], found["short"])
            continue
        picks = found["picks"]
        unlisted = sum(not d["allergens"] for d in picks) if cautious else 0
        matched = sum(query in (d["name"] + d["cuisine"]).lower() for d in picks)
        liked = sum(d["rating"] for d in picks) / len(picks)
        variety = len({base(d) for d in picks}) / len(picks)
        rank = (unlisted, -matched, -(liked + variety), found["total"], venue)
        if not best or rank < best[0]:
            best = rank, venue, picks, found["total"]
    if not best:
        return dict(code="NO_PLAN", cheapest=cheapest)
    _, venue, picks, total = best
    items = {}
    for guest, d in zip(guests, picks):
        item = items.setdefault(d["id"], dict(dish=d, quantity=0, people=[]))
        item["quantity"] += 1
        item["people"].append(guest["name"])
    return dict(
        restaurant=restaurants[venue]["name"],
        restaurant_id=venue,
        items=list(items.values()),
        total=total,
        per_person=round(total / len(guests)),
        eta=max(d["eta"] for d in picks),
        # Missing information is not the same as allergen-free.
        unlisted=sorted({d["name"] for d in picks if cautious and not d["allergens"]}),
    )
