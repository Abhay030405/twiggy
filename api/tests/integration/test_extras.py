"""Meal plans, price comparison and spending."""

import pytest

from api.app.agent import COUNT, extras, number
from api.app.catalog import dishes, restaurants
from api.app.policy import DIETS

PARTY = "Dinner for 5 under ₹1500, 2 veg, 1 jain, one allergic to peanuts"


def eaters(*diets, allergens=()):
    return [dict(name=f"P{i}", diet=d, allergens=[*allergens]) for i, d in enumerate(diets)]


@pytest.mark.parametrize("city", ["Bengaluru", "Pune", "Delhi"])
def test_everyone_gets_a_dish_they_can_eat(user, city):
    _, call, _ = user(city=city)
    people = eaters("veg", "jain", "eggetarian", "nonveg", allergens=["peanut"])
    people[3]["allergens"] = ["dairy"]
    plan = call("tools/plan_meal", people=people, max_total=1500)
    served = [name for item in plan["items"] for name in item["people"]]
    assert sorted(served) == ["P0", "P1", "P2", "P3"]
    assert plan["total"] <= 1500
    assert plan["total"] == sum(i["dish"]["price"] * i["quantity"] for i in plan["items"])
    diet = {p["name"]: p for p in people}
    for item in plan["items"]:
        d = item["dish"]
        assert d["restaurant_id"] == plan["restaurant_id"]
        assert restaurants[d["restaurant_id"]]["is_open"]
        assert restaurants[d["restaurant_id"]]["city"] == city
        for name in item["people"]:
            assert d["veg_type"] in DIETS[diet[name]["diet"]]
            assert diet[name]["diet"] != "jain" or d["jain_friendly"]
            assert not set(diet[name]["allergens"]) & set(d["allergens"])


def test_host_restrictions_cover_the_whole_meal(user):
    _, call, _ = user(diet="veg", allergens=["dairy"])
    plan = call("tools/plan_meal", people=eaters("nonveg", "nonveg", "nonveg"))
    for item in plan["items"]:
        assert item["dish"]["veg_type"] == "veg"
        assert "dairy" not in item["dish"]["allergens"]


def test_impossible_plans_say_why(user):
    _, call, _ = user()
    short = call("tools/plan_meal", people=eaters("veg", "veg"), max_total=100)
    assert short["code"] == "NO_PLAN" and short["cheapest"] > 100
    odd = call("tools/plan_meal", people=eaters("veg", allergens=["sesame"]))
    assert odd["code"] == "UNKNOWN_ALLERGEN"


def test_yes_to_a_plan_fills_the_bag_but_never_orders(user):
    _, call, chat = user()
    r = chat(PARTY, web=True)
    assert r["action"] == "plan" and r["plan"]["size"] == 5
    assert not call("cart", "GET")["lines"]
    # A guest's allergy belongs to this meal, not to the account.
    assert call("state", "GET")["profile"]["allergens"] == []
    added = chat("yes", web=True, reply_to=r["turn_id"])
    assert added["action"] == "preview"
    assert added["quote"]["total"] == r["plan"]["total"] <= 1500
    assert sum(d["quantity"] for d in added["quote"]["lines"]) == 5
    assert not any("peanut" in d["allergens"] for d in added["quote"]["lines"])
    assert call("state", "GET")["order"] is None
    placed = chat("yes", web=True, reply_to=added["turn_id"])
    assert placed["action"] == "placed"


def test_a_plan_never_replaces_a_bag_silently(user):
    _, call, chat = user()
    before = call("cart/items", dish_id="D0601", quantity=1)
    r = chat(PARTY, web=True)
    asked = chat("add it", web=True, reply_to=r["turn_id"])
    assert asked["action"] == "plan" and asked["plan"]["replaces"]
    assert call("cart", "GET") == before
    done = chat("replace my bag", web=True, reply_to=asked["turn_id"])
    assert done["quote"]["total"] == r["plan"]["total"]


def test_refusing_a_plan_changes_nothing(user):
    _, call, chat = user()
    r = chat(PARTY, web=True)
    assert "unchanged" in chat("no", web=True, reply_to=r["turn_id"])["message"]
    assert not call("cart", "GET")["lines"]


def test_filling_a_bag_is_all_or_nothing(user):
    _, call, _ = user(allergens=["dairy"])
    menu = [d for d in dishes.values() if d["restaurant_id"] == "R001"]
    good = next(d for d in dishes.values() if not d["allergens"]
                and restaurants[d["restaurant_id"]]["is_open"]
                and restaurants[d["restaurant_id"]]["city"] == "Bengaluru")
    bad = next(d for d in dishes.values() if "dairy" in d["allergens"]
               and restaurants[d["restaurant_id"]]["is_open"]
               and restaurants[d["restaurant_id"]]["city"] == "Bengaluru")
    assert menu
    before = call("cart/items", dish_id=good["id"], quantity=1)
    items = [dict(dish_id=good["id"]), dict(dish_id=bad["id"])]
    for replace in (True, False):
        r = call("tools/fill_cart", items=items, replace_bag=replace)
        assert r["code"] in ("BLOCKED", "DIFFERENT_RESTAURANT")
        assert call("cart", "GET") == before


def test_comparison_is_the_same_dish_and_allowed(user):
    _, call, _ = user()
    seen = 0
    for d in list(dishes.values())[:120]:
        found = call("tools/compare_prices", dish_id=d["id"])
        prices = [o["price"] for o in found["others"]]
        assert prices == sorted(prices)
        assert found["saving"] == max(0, d["price"] - min(prices, default=d["price"]))
        for o in found["others"]:
            seen += 1
            venue = restaurants[o["restaurant_id"]]
            assert o["name"] == d["name"] and venue["is_open"]
            assert o["restaurant_id"] != d["restaurant_id"]
            assert venue["city"] == "Bengaluru"
    assert seen
    assert call("tools/compare_prices", dish_id="nope")["code"] == "NOT_FOUND"


def test_genie_compares_the_dish_in_the_bag(user):
    _, call, chat = user()
    dear = next(
        d["id"]
        for d in dishes.values()
        if restaurants[d["restaurant_id"]]["city"] == "Bengaluru"
        and restaurants[d["restaurant_id"]]["is_open"]
        and call("tools/compare_prices", dish_id=d["id"])["saving"]
    )
    before = call("cart/items", dish_id=dear)
    r = chat("is it cheaper anywhere else?", web=True)
    assert r["table"]["pick"]["dish"]["price"] < dishes[dear]["price"]
    assert call("cart", "GET") == before


def test_spending_counts_only_real_orders(user):
    _, call, chat = user(budget=200)
    assert "haven’t spent" in chat("how much have i spent this month", web=True)["message"]
    totals = []
    for quantity in (1, 2):
        call("cart/items", dish_id="D0601", quantity=quantity)
        q = call("previews")
        order = call("tools/preview_order")
        r = chat("yes", confirmation_id=order["confirmation_id"])
        totals.append(r["order"]["total"])
        assert q["total"] == order["total"]
    s = call("tools/get_spending")
    assert (s["total"], s["orders"]) == (sum(totals), 2)
    assert s["over_budget"] == sum(t > 200 for t in totals)
    call("tools/cancel_order", order_id=r["order"]["order_id"])
    assert call("tools/get_spending")["total"] == totals[0]


@pytest.mark.parametrize(
    "text,size",
    [
        ("dinner for 5 under 1500", 5),
        ("we are 4 people, all veg", 4),
        ("me and 3 friends want biryani", 4),
        ("paanch log hain", 5),
        ("family of 4", 4),
        ("we're 4, one's allergic to nuts", 4),
        ("3 friends coming over", 4),
        ("lunch for 300", None),
        ("dinner for 2 rs", None),
        ("order dosa for two", None),
        ("something spicy under 300", None),
    ],
)
def test_party_size(text, size):
    assert extras.party(text, COUNT, number) == size


def test_diets_cover_everyone():
    def diets(text, size):
        found = extras.guests(text, size, COUNT, number)
        return found and sorted(g["diet"] for g in found)

    assert diets("5 people, 2 veg, 1 jain", 5) == ["jain", "nonveg", "nonveg", "veg", "veg"]
    assert diets("4 of us, 1 jain, rest veg", 4) == ["jain", "veg", "veg", "veg"]
    assert diets("3 people, 1 non-veg", 3) == ["nonveg"] * 3
    assert diets("3 people, 2 of them are veg", 3) == ["nonveg", "veg", "veg"]
    assert diets("3 people, 2 veg, 2 jain", 3) is None


@pytest.mark.parametrize(
    "text,known,unknown",
    [
        ("one allergic to peanuts, dairy and soy", ["dairy", "peanut", "soy"], []),
        ("no tree nuts, under 1500", ["tree_nut"], []),
        ("one has a nut allergy", ["peanut", "tree_nut"], []),
        ("one is allergic to sesame", [], ["sesame"]),
        ("allergic to peanuts and sesame", ["peanut"], ["sesame"]),
        ("no more than 1500", [], []),
        ("someone has an allergy", [], [""]),
        ("sesame-free please", [], ["sesame"]),
        ("dairy nahi, 2 jain", ["dairy"], []),
        ("do jain, peanut nahi, max 1500", ["peanut"], []),
        ("2 veg and 3 non-veg", [], []),
    ],
)
def test_allergies_are_read_or_questioned(text, known, unknown):
    assert extras.allergens(text) == (known, unknown)


def test_vegan_means_no_dairy_or_egg(user):
    _, _, chat = user()
    r = chat("Dinner for 5, vegan", web=True)
    for item in r["plan"]["items"]:
        assert item["dish"]["veg_type"] == "veg"
        assert not {"dairy", "egg"} & set(item["dish"]["allergens"])


def test_diets_kitchens_never_publish_are_not_promised(user):
    _, _, chat = user()
    r = chat("dinner for 4, halal", web=True)
    assert r["action"] == "clarify" and "plan" not in r


def test_a_missing_craving_does_not_become_dessert(user):
    # No open kitchen in Bengaluru makes biryani.
    _, _, chat = user()
    r = chat("biryani for 4 people", web=True)
    assert "couldn’t fit biryani" in r["message"]
    for item in r["plan"]["items"]:
        assert item["dish"]["cuisine"] != "Desserts"
        assert "Jeera Rice" not in item["dish"]["name"]
    sweet = chat("dessert for 4 people", web=True)["plan"]["items"]
    assert all(i["dish"]["cuisine"] == "Desserts" for i in sweet)


def test_prices_are_not_rice(user):
    _, _, chat = user()
    assert chat("compare prices", web=True)["action"] == "clarify"


def test_unknown_allergy_stops_the_plan(user):
    _, _, chat = user()
    r = chat("dinner for 4, one is allergic to sesame", web=True)
    assert r["action"] == "clarify" and "plan" not in r
