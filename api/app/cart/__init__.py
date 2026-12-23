import os
import secrets
import time
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from ..assistants import charge, require_person
from ..catalog import nearby
from ..policy import match_text, violations

IST = timezone(timedelta(hours=5, minutes=30))
MAX_KITCHENS = 3
SPEED = float(os.getenv("SIM_SPEED", "1"))
if SPEED <= 0:
    raise ValueError("SIM_SPEED must be positive")


def missing(s):
    """What this person still has to do before they can place an order."""
    if s["sandbox"]:
        return None
    if not s["member"]:
        return "SIGN_IN_REQUIRED"
    if not s["address"]:
        return "ADDRESS_REQUIRED"
    return None if s["confirmed"] else "PREFERENCES_REQUIRED"


def destination(s):
    if a := s["address"]:
        return f"{a['line']}, {a['area']}, {a['city']} {a['pincode']}"
    return s["profile"]["city"] + " centre" if s["sandbox"] else "No address yet"


def cart(s):
    restaurants, dishes = nearby(s["address"])
    lines = [dict(dishes[k], quantity=q) for k, q in s["cart"].items()]
    total = sum(d["price"] * d["quantity"] for d in lines)
    kitchens = []
    for venue in dict.fromkeys(d["restaurant_id"] for d in lines):
        r = restaurants[venue]
        own = [d for d in lines if d["restaurant_id"] == venue]
        prep = max(d["prep_minutes"] for d in own)
        kitchens.append(
            dict(
                restaurant_id=venue,
                restaurant=r["name"],
                total=sum(d["price"] * d["quantity"] for d in own),
                eta=prep + r["travel"],
                prep=prep,
                travel=r["travel"],
                distance_km=r["distance_km"],
            )
        )
    # Every kitchen delivers separately. The bag is complete with the slowest.
    last = max(kitchens, key=lambda k: k["eta"], default={})
    return dict(
        lines=lines,
        total=total,
        version=s["version"],
        eta=last.get("eta", 0),
        eta_breakdown={k: last.get(k, 0) for k in ("prep", "travel", "distance_km")},
        kitchens=kitchens,
        over_budget=total > s["profile"]["budget"],
        deliver_to=destination(s),
    )


def offsets(basket):
    """Simulated seconds from placement to each delivery stage."""
    stages = dict(
        PLACED=0,
        ACCEPTED=20,
        PREPARING=45,
        OUT_FOR_DELIVERY=basket["eta_breakdown"]["prep"] * 60,
        DELIVERED=basket["eta"] * 60,
    )
    return {k: v / SPEED for k, v in stages.items()}


def release(profile):
    """Drop limits that applied to one request. Allergens always persist."""
    for key in ("cap", "max_eta", "min_spice", "request_diet"):
        profile.pop(key, None)


def status(order):
    current = "PLACED"
    for stage, at in order["timeline"].items():
        if time.time() >= at:
            current = stage
    cancelled = order.get("cancelled")
    # There is no payment gateway. Placing an order counts as paying for it.
    return dict(
        order,
        status="CANCELLED" if cancelled else current,
        payment="REFUNDED" if cancelled else "PAID",
    )


def spending(s):
    """This calendar month in India. Cancelled orders cost nothing."""
    now = datetime.now(IST)
    placed = [
        o
        for o in s["orders"].values()
        if not o.get("cancelled")
        and datetime.fromtimestamp(o["timeline"]["PLACED"], IST).strftime("%Y%m")
        == now.strftime("%Y%m")
    ]
    total = sum(o["total"] for o in placed)
    counts = {}
    for o in placed:
        for line in o["lines"]:
            counts[line["name"]] = counts.get(line["name"], 0) + line["quantity"]
    budget = s["profile"]["budget"]
    return dict(
        month=now.strftime("%B"),
        total=total,
        orders=len(placed),
        average=round(total / len(placed)) if placed else 0,
        budget=budget,
        over_budget=sum(o["total"] > budget for o in placed),
        top_dish=max(counts, key=counts.get, default=None),
    )


def run(s, tool, a):
    p = s["profile"]
    restaurants, dishes = nearby(s["address"])
    if tool == "get_profile":
        return p
    if tool == "view_cart":
        return cart(s)
    if tool == "get_spending":
        return spending(s)
    if tool == "get_usual":
        scores = {}
        for order in s["orders"].values():
            if order.get("cancelled"):
                continue
            age = time.time() - order["timeline"]["PLACED"]
            for line in order["lines"]:
                k = line["id"]
                scores[k] = scores.get(k, 0) + line["quantity"] * 0.5 ** (age / 604800)
        return {
            "dishes": [
                dishes[k]
                for k in sorted(scores, key=scores.get, reverse=True)
                if k in dishes
                and not violations(
                    p, dishes[k], restaurants[dishes[k]["restaurant_id"]]
                )
                and dishes[k]["price"] <= p.get("cap", 999999)
            ][:3]
        }
    if tool == "get_menu":
        r = restaurants.get(a.restaurant_id.upper())
        if not r:
            return {"code": "NOT_FOUND"}
        items = []
        for d in dishes.values():
            if d["restaurant_id"] == r["id"]:
                reasons = violations(p, d, r)
                items.append(dict(d, safe_for_you=not reasons, reasons=reasons))
        return dict(r, dishes=items)
    if tool == "search_restaurants":
        query, cuisine, city = map(match_text, (a.query, a.cuisine, a.city))
        matches = []
        hidden = personal = 0
        for d in dishes.values():
            r = restaurants[d["restaurant_id"]]
            if r["city"] != p["city"] or (a.city and city != r["city"].lower()):
                continue
            if (
                query
                not in " ".join([d["name"], r["name"], r["cuisine"], d["id"]]).lower()
            ):
                continue
            if (
                cuisine not in r["cuisine"].lower()
                or r["rating"] < a.min_rating
                or d["rating"] < a.min_dish_rating
            ):
                continue
            if (
                not a.spice_min <= d["spice_level"] <= a.spice_max
                or d["eta"] > a.max_eta_minutes
            ):
                continue
            if d["price"] > min(a.max_price, p.get("cap", 999999)):
                continue
            if violations(p, d, r) or violations(dict(p, diet=a.diet), d, r):
                hidden += 1
                saved = dict(p, request_diet="nonveg")
                personal += r["is_open"] and bool(violations(saved, d, r))
                continue
            matches.append(dict(d, distance_km=r["distance_km"], is_open=True))
        # "biryani" means the dish before it means Biryani Express's desserts.
        matches.sort(
            key=lambda d: (
                query not in d["name"].lower(),
                d[a.sort_by] if a.sort_by != "rating" else -d["rating"],
            )
        )
        selected = matches[: a.limit]
        return dict(
            dishes=selected,
            hidden=hidden,
            hidden_by_profile=personal,
            count=len(matches),
            restaurants=[
                restaurants[k]
                for k in dict.fromkeys(d["restaurant_id"] for d in selected)
            ],
        )
    if tool == "replace_cart_item":
        if a.expected_version != s["version"]:
            return {"code": "CART_CHANGED"}
        old, new = a.source_dish_id.upper(), a.replacement_dish_id.upper()
        if old not in s["cart"] or new not in dishes or old == new:
            return {"code": "NOT_FOUND"}
        if dishes[old]["restaurant_id"] != dishes[new]["restaurant_id"]:
            return {"code": "DIFFERENT_RESTAURANT"}
        items = s["cart"].copy()
        items[new] = items.get(new, 0) + items.pop(old)
        if items[new] > 20:
            return {"code": "INVALID_QUANTITY"}
        candidate = cart(dict(s, cart=items))
        if candidate["total"] > p.get("cap", 999999):
            return {"code": "OVER_LIMIT"}
        for d in candidate["lines"]:
            reasons = violations(p, d, restaurants[d["restaurant_id"]])
            if reasons:
                return dict(code="BLOCKED", reasons=reasons)
        s.update(cart=items, version=s["version"] + 1, quote=None)
        return cart(s)
    if tool == "fill_cart":
        # Work on a copy, so the bag gets every dish or stays as it was.
        items = {} if a.replace_bag else s["cart"].copy()
        draft = dict(s, cart=items, profile=dict(p))
        if not items:
            release(draft["profile"])
        for item in a.items:
            args = SimpleNamespace(dish_id=item.dish_id, quantity=item.quantity)
            result = run(draft, "add_to_cart", args)
            if "code" in result:
                return result
        s.update(
            cart=draft["cart"],
            profile=draft["profile"],
            version=s["version"] + 1,
            quote=None,
        )
        return cart(s)
    if tool in ("add_to_cart", "update_cart_item", "clear_cart"):
        items = s["cart"].copy()
        if tool == "clear_cart":
            items.clear()
            release(p)
        else:
            k = a.dish_id.upper()
            if k not in dishes or (tool == "update_cart_item" and k not in items):
                return {"code": "NOT_FOUND"}
            q = a.quantity + (items.get(k, 0) if tool == "add_to_cart" else 0)
            if not 0 <= q <= 20 or (tool == "add_to_cart" and a.quantity == 0):
                return {"code": "INVALID_QUANTITY"}
            d = dishes[k]
            if q:
                reasons = violations(p, d, restaurants[d["restaurant_id"]])
                if reasons:
                    choices = [
                        other
                        for other in dishes.values()
                        if other["restaurant_id"] == d["restaurant_id"]
                        and other["price"] * q <= p.get("cap", 999999)
                        and not violations(
                            p, other, restaurants[other["restaurant_id"]]
                        )
                    ]
                    choices.sort(key=lambda other: abs(other["price"] - d["price"]))
                    return dict(
                        code="BLOCKED", reasons=reasons, alternatives=choices[:3]
                    )
                venues = {dishes[i]["restaurant_id"] for i in items}
                if venues and d["restaurant_id"] not in venues:
                    # Another kitchen means another delivery, so it is opt-in.
                    if not getattr(a, "separate_kitchen", False):
                        return {"code": "DIFFERENT_RESTAURANT"}
                    if len(venues) >= MAX_KITCHENS:
                        return {"code": "TOO_MANY_KITCHENS"}
                items[k] = q
            else:
                items.pop(k)
        if sum(dishes[k]["price"] * q for k, q in items.items()) > p.get("cap", 999999):
            return {"code": "OVER_LIMIT"}
        s.update(cart=items, version=s["version"] + 1, quote=None)
        return cart(s)
    if tool in ("track_order", "cancel_order"):
        orders = s["orders"]
        oid = a.order_id or (
            next(reversed(orders), None) if tool == "track_order" else None
        )
        if oid not in orders:
            return {"code": "NOT_FOUND"}
        o = orders[oid]
        if tool == "cancel_order":
            if status(o)["status"] not in ("PLACED", "ACCEPTED", "CANCELLED"):
                return {"code": "TOO_LATE"}
            o.update(cancelled=True, reason=a.reason)
        return status(o)
    if tool == "place_order":
        for o in s["orders"].values():
            if o["confirmation_id"] == a.confirmation_id:
                return status(o)
        if need := missing(s):
            return {"code": need}
        quote = s["quote"]
        if not quote or quote["confirmation_id"] != a.confirmation_id:
            return {"code": "CART_CHANGED"}
        if quote["expires_at"] <= time.time():
            return {"code": "PREVIEW_EXPIRED"}
    if tool not in ("place_order", "preview_order"):
        raise ValueError("Unknown command")
    basket = cart(s)
    if not basket["lines"]:
        return {"code": "EMPTY_CART"}
    if basket["total"] > p.get("cap", 999999) or any(
        violations(p, d, restaurants[d["restaurant_id"]]) for d in basket["lines"]
    ):
        return {"code": "BLOCKED"}
    high = basket["total"] > 2000
    if tool == "preview_order":
        s["quote"] = dict(
            basket,
            confirmation_id="cnf_" + secrets.token_hex(16),
            expires_at=time.time() + 300,
            requires_high_value_ack=high,
        )
        return s["quote"]
    if any(quote.get(k) != v for k, v in basket.items()):
        return {"code": "CART_CHANGED"}
    if high and not a.acknowledge_high_value:
        return {"code": "CONFIRM_AGAIN"}
    if high and s.get("guard") is not None:
        if refusal := require_person(s):
            return refusal
    now = time.time()
    if refusal := charge(s, basket, now):
        return refusal
    placed = []
    for i, k in enumerate(basket["kitchens"]):
        venue = k["restaurant_id"]
        items = {
            d: q for d, q in s["cart"].items() if dishes[d]["restaurant_id"] == venue
        }
        own = cart(dict(s, cart=items))
        # One approval, one order per kitchen. The last keeps the approved ID, so a
        # retry finds it. The others derive theirs from it, which stays unique.
        final = i == len(basket["kitchens"]) - 1
        cid = quote["confirmation_id"] + ("" if final else f":{i + 1}")
        start = now + i / 1000
        placed.append(
            {
                **quote,
                **own,
                "approved_by": "elicitation"
                if s.get("approval")
                else (
                    "person" if s.get("guard", {}).get("kind") == "browser" else "agent"
                ),
                "confirmation_id": cid,
                "order_id": "ord_" + secrets.token_hex(8),
                "timeline": {stage: start + at for stage, at in offsets(own).items()},
            }
        )
    for order in placed:
        if a := s["address"]:
            order["home"] = [a["lat"], a["lng"]]
        if len(placed) > 1:
            order["also"] = [
                dict(
                    order_id=o["order_id"],
                    restaurant=o["lines"][0]["restaurant"],
                    total=o["total"],
                    eta=o["eta"],
                )
                for o in placed
                if o is not order
            ]
        s["orders"][order["order_id"]] = order
    s.update(cart={}, quote=None, version=s["version"] + 1)
    release(p)
    return status(order)
