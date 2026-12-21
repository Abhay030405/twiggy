"""One bag, several kitchens: one approval and one order for each."""

from concurrent.futures import ThreadPoolExecutor

import pytest

from api.app.catalog import dishes, restaurants
from api.app.policy import violations

HOST = dict(city="Bengaluru", diet="nonveg", allergens=[])


def spread(count):
    """One eligible dish from each of several open kitchens."""
    found = {}
    for d in dishes.values():
        if not violations(HOST, d, restaurants[d["restaurant_id"]]):
            found.setdefault(d["restaurant_id"], d)
    return list(found.values())[:count]


def fill(call, picks, quantity=1):
    for d in picks:
        r = call(
            "tools/add_to_cart",
            dish_id=d["id"],
            quantity=quantity,
            separate_kitchen=True,
        )
        assert "code" not in r, r
    return r


def test_second_kitchen_needs_consent(user):
    _, call, _ = user()
    a, b, c, d = spread(4)
    call("tools/add_to_cart", dish_id=a["id"])
    before = call("cart", "GET")
    refused = call("tools/add_to_cart", dish_id=b["id"])
    assert refused["code"] == "DIFFERENT_RESTAURANT" and call("cart", "GET") == before
    bag = fill(call, [b, c])
    assert [k["restaurant_id"] for k in bag["kitchens"]] == [
        x["restaurant_id"] for x in (a, b, c)
    ]
    assert bag["total"] == sum(k["total"] for k in bag["kitchens"])
    assert bag["eta"] == max(k["eta"] for k in bag["kitchens"])
    more = call("tools/add_to_cart", dish_id=d["id"], separate_kitchen=True)
    assert more["code"] == "TOO_MANY_KITCHENS" and call("cart", "GET") == bag
    # A kitchen already in the bag needs no second answer.
    assert "code" not in call("tools/add_to_cart", dish_id=a["id"])


def test_one_approval_places_one_order_per_kitchen(user):
    _, call, _ = user()
    picks = spread(3)
    fill(call, picks)
    quote = call("tools/preview_order")
    body = dict(confirmation_id=quote["confirmation_id"])

    def place(_):
        return call("tools/place_order", **body)["order_id"]

    with ThreadPoolExecutor(6) as pool:
        assert len(set(pool.map(place, range(6)))) == 1
    orders = call("orders", "GET")["orders"]
    assert len(orders) == 3
    assert sum(o["total"] for o in orders) == quote["total"]
    ids = {o["order_id"] for o in orders}
    for o in orders:
        assert len({d["restaurant_id"] for d in o["lines"]}) == 1
        assert {k["order_id"] for k in o["also"]} == ids - {o["order_id"]}
        assert o["payment"] == "PAID"
    state = call("state", "GET")
    assert {o["order_id"] for o in state["orders"]} == ids
    assert not state["cart"]["lines"]


def test_splitting_does_not_avoid_the_second_yes(user):
    _, call, _ = user()
    a, b = spread(2)
    bag = fill(call, [a, b], quantity=5)
    assert bag["total"] > 2000 and all(k["total"] <= 2000 for k in bag["kitchens"])
    quote = call("tools/preview_order")
    assert quote["requires_high_value_ack"]
    body = dict(confirmation_id=quote["confirmation_id"])
    assert call("tools/place_order", **body)["code"] == "CONFIRM_AGAIN"
    assert call("orders", "GET")["orders"] == []


def test_cancelling_one_kitchen_leaves_the_other(user):
    _, call, _ = user()
    fill(call, spread(2))
    quote = call("tools/preview_order")
    done = call("tools/place_order", confirmation_id=quote["confirmation_id"])
    gone = call("tools/cancel_order", order_id=done["order_id"])
    assert (gone["status"], gone["payment"]) == ("CANCELLED", "REFUNDED")
    other = call("tools/track_order", order_id=done["also"][0]["order_id"])
    assert (other["status"], other["payment"]) == ("PLACED", "PAID")


def test_restrictions_hold_in_every_kitchen(user):
    _, call, _ = user(diet="veg", allergens=["dairy"])
    veg = next(
        d
        for d in dishes.values()
        if not violations(
            dict(HOST, diet="veg", allergens=["dairy"]),
            d,
            restaurants[d["restaurant_id"]],
        )
    )
    call("tools/add_to_cart", dish_id=veg["id"])
    for d in dishes.values():
        venue = restaurants[d["restaurant_id"]]
        if venue["is_open"] and venue["city"] == "Bengaluru" and "dairy" in d["allergens"]:
            r = call("tools/add_to_cart", dish_id=d["id"], separate_kitchen=True)
            assert r["code"] == "BLOCKED"
            break


def test_map_belongs_to_the_owner(user, client):
    _, call, _ = user()
    fill(call, spread(1))
    quote = call("tools/preview_order")
    done = call("tools/place_order", confirmation_id=quote["confirmation_id"])
    venue = restaurants[done["lines"][0]["restaurant_id"]]
    seen = call(f"orders/{done['order_id']}/map", "GET")
    assert seen["kitchen"] == [venue["lat"], venue["lng"]]
    assert seen["leaves"] < seen["arrives"] and not seen["cancelled"]
    token, _, _ = user()
    path = f"/api/orders/{done['order_id']}/map"
    head = {"Authorization": "Bearer " + token}
    assert client.get(path, headers=head).status_code == 404


@pytest.mark.parametrize("answer,count", [("order from both", 2), ("start a new bag", 1)])
def test_genie_asks_before_a_second_kitchen(user, answer, count):
    _, call, chat = user()
    a, b = spread(2)
    before = call("tools/add_to_cart", dish_id=a["id"])
    asked = chat("add it", web=True, focus=b["id"])
    assert asked["action"] == "clarify" and asked["clash"]["dish_id"] == b["id"]
    assert call("cart", "GET") == before
    # A bare yes doesn't choose between the two.
    assert chat("yes", web=True, reply_to=asked["turn_id"])["action"] == "clarify"
    assert call("cart", "GET") == before
    r = chat(answer, web=True, reply_to=asked["turn_id"])
    assert r["action"] == "preview" and len(r["quote"]["kitchens"]) == count
    placed = chat("yes", web=True, reply_to=r["turn_id"])
    assert placed["action"] == "placed"
    assert len(call("orders", "GET")["orders"]) == count
