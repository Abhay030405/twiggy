"""Genie on the web suggests and explains. It never fills a cart unasked or orders."""

import pytest

from api.app.catalog import dishes


def ask(chat, text, **extra):
    return chat(text, suggest=True, **extra)


def bag(call):
    return {d["id"]: d["quantity"] for d in call("cart", "GET")["lines"]}


@pytest.fixture
def genie(user):
    _, call, chat = user()
    return call, chat


def test_suggestion_answers_each_part_and_leaves_the_bag_alone(genie):
    call, chat = genie
    r = ask(
        chat,
        "Something spicy and vegetarian, under ₹300, with no peanuts. "
        "Can it get here in 30 minutes?",
    )
    pick = r["table"]["pick"]
    assert r["action"] == "suggest"
    assert [m["label"] for m in pick["match"]] == [
        "Spicy",
        "Vegetarian",
        "Under ₹300",
        "In 30 minutes",
        "No peanuts",
    ]
    d = pick["dish"]
    assert d["spice_level"] >= 4 and d["veg_type"] == "veg"
    assert d["price"] < 300 and d["eta"] <= 30 and "peanut" not in d["allergens"]
    assert not bag(call)
    state = call("state", "GET")
    assert state["quote"] is None and state["order"] is None
    assert state["profile"]["allergens"] == ["peanut"]
    assert not {"cap", "max_eta", "min_spice"} & set(state["profile"])


def test_alternatives_miss_one_thing_and_never_list_an_exclusion(genie):
    r = ask(genie[1], "spicy veg under 200, 25 min, no dairy")
    assert r["table"]["others"]
    for o in r["table"]["others"]:
        assert "dairy" not in o["dish"]["allergens"]
        missed = [m for m in o["match"] if m["state"] == "miss"]
        assert len(missed) == 1 if missed else o["why"].startswith("Fits")


def test_missing_allergens_are_unknown(user):
    _, _, chat = user(allergens=["peanut", "fish"])
    for text in ("dosa", "noodles", "gulab jamun"):
        pick = ask(chat, text)["table"]["pick"]
        states = {m["label"]: m["state"] for m in pick["match"]}
        # The catalog never tags fish, so it can never be reported as clear.
        assert states["No fish"] == "unknown"
        listed = bool(pick["dish"]["allergens"])
        assert states["No peanuts"] == ("ok" if listed else "unknown")


@pytest.mark.parametrize("city", ["Bengaluru", "Chennai"])
def test_allergy_outranks_the_craving(user, city):
    # Bengaluru has no seafood kitchen, and the reason should still be the allergy.
    _, _, chat = user(city=city)
    r = ask(chat, "Prawn curry, but I’m allergic to shellfish")
    assert r["action"] == "no_match" and r["table"]["pick"] is None
    assert "shellfish" in r["message"]
    assert r["table"]["others"]
    for o in r["table"]["others"]:
        assert "shellfish" not in o["dish"]["allergens"]


@pytest.mark.parametrize(
    "text,check",
    [
        (
            "kuch teekha, veg, teen sau se kam",
            lambda d: d["price"] < 300 and d["spice_level"] > 3 and d["veg_type"] == "veg",
        ),
        (
            "Kuch meetha, veg, 200 ke andar",
            lambda d: d["cuisine"] == "Desserts" and d["price"] < 200,
        ),
        ("Something light, jain", lambda d: d["jain_friendly"] and d["spice_level"] < 2),
        ("non veg curry under 300", lambda d: d["veg_type"] == "nonveg"),
        ("dosa", lambda d: "dosa" in d["name"].lower()),
        ("paneer", lambda d: "paneer" in d["name"].lower()),
        ("dosa from sweet corner 85", lambda d: d["restaurant_id"] == "R085"),
        ("anything from Sweet Corner 85", lambda d: d["restaurant_id"] == "R085"),
        ("Something rich, veg", lambda d: d["cuisine"] == "North Indian"),
        ("Chinese under 250", lambda d: d["cuisine"] == "Chinese" and d["price"] < 250),
    ],
)
def test_wording(genie, text, check):
    r = ask(genie[1], text)
    assert check(r["table"]["pick"]["dish"]), r


def test_crowded_restaurant_names_do_not_hide_a_dish(user):
    _, _, chat = user(city="Chennai")
    for text in ("biryani", "chicken biryani", "dosa under 400"):
        pick = ask(chat, text)["table"]["pick"]
        assert text.split()[0] in pick["dish"]["name"].lower()


@pytest.mark.parametrize("sort", ["rating", "price", "eta"])
def test_dish_names_rank_before_restaurant_names(user, sort):
    _, call, _ = user(city="Chennai")
    rows = call(
        "tools/search_restaurants", query="biryani", sort_by=sort, limit=50
    )["dishes"]
    # Chennai has over 50 of them, and 75 other dishes from "Biryani" kitchens.
    assert len(rows) == 50
    assert all("biryani" in d["name"].lower() for d in rows)


def test_kitchens_stay_in_the_city(user):
    _, call, _ = user(city="Pune")
    rows = call("kitchens", "GET")["kitchens"]
    assert len(rows) == 20 and rows[0]["is_open"]
    near = [r["distance_km"] for r in rows if r["is_open"]]
    assert near == sorted(near)


def test_search_counts_what_preferences_hide(user):
    def search(call, **args):
        return call("tools/search_restaurants", limit=50, **args)

    _, everything, _ = user()
    _, careful, _ = user(diet="veg", allergens=["dairy"])
    a, b = search(everything), search(careful)
    assert a["hidden_by_profile"] == 0
    assert b["hidden_by_profile"] == a["count"] - b["count"] > 0
    rated = search(everything, min_dish_rating=4.7, sort_by="price")
    assert rated["dishes"] and all(d["rating"] >= 4.7 for d in rated["dishes"])


def test_unknown_requests_are_not_ignored(genie):
    r = ask(genie[1], "sushi under 300")
    assert r["action"] == "no_match" and "Sushi" in r["table"]["asks"]
    assert ask(genie[1], "no onions")["action"] == "clarify"
    assert "table" not in ask(genie[1], "hello")


def test_edits_need_an_instruction_and_the_same_kitchen(genie):
    call, chat = genie
    call("cart/items", dish_id="D2114")
    r = ask(chat, "make it two, aur ek idli bhi", focus="D2114")
    assert "Done: 2 ×" in r["message"], r
    assert bag(call)["D2114"] == 2 and len(bag(call)) == 2
    assert "Done: 3 ×" in ask(chat, "teen kar do", focus="D2114")["message"]
    ask(chat, "remove idli")
    assert bag(call) == {"D2114": 3}
    other = next(k for k, d in dishes.items() if d["restaurant"] == "Royal Darbar 61")
    r = ask(chat, "make it two", focus=other)
    assert "order from both" in r["message"]
    assert "1 to 20" in ask(chat, "make it 40", focus="D2114")["message"]
    # Amounts and times are not portions.
    ask(chat, "dosa under 300 in 20 min")
    assert bag(call) == {"D2114": 3}


@pytest.mark.parametrize(
    "text", ["yes", "haan order kar do", "place it", "order now", "confirm"]
)
def test_chat_cannot_order(genie, text):
    call, chat = genie
    call("cart/items", dish_id="D2114")
    quote = call("previews")
    r = ask(chat, text, confirmation_id=quote["confirmation_id"])
    state = call("state", "GET")
    assert "can’t place it" in r["message"] and state["order"] is None
    assert state["cart"]["total"] == 272


def test_history_membership_and_usual(user):
    _, call, chat = user()
    _, stranger, _ = user()
    assert call("orders", "GET") == {"orders": []}
    assert call("state", "GET")["email"] is None
    for _ in range(2):
        call("cart/items", dish_id="D2102")
        quote = call("previews")
        placed = chat("yes", confirmation_id=quote["confirmation_id"])
        assert placed["action"] == "placed"
    rows = call("orders", "GET")["orders"]
    assert len(rows) == 2
    assert rows[0]["timeline"]["PLACED"] > rows[1]["timeline"]["PLACED"]
    assert stranger("orders", "GET") == {"orders": []}
    assert ask(chat, "my usual")["table"]["pick"]["dish"]["id"] == "D2102"


def test_usual_rechecks_current_exclusions(user):
    from api.app.db import transact

    token, call, _ = user()
    dish = next(
        d
        for d in call("tools/search_restaurants", limit=50)["dishes"]
        if d["allergens"]
    )
    call("cart/items", dish_id=dish["id"])
    quote = call("previews")
    call("tools/place_order", confirmation_id=quote["confirmation_id"])
    assert call("tools/get_usual")["dishes"][0]["id"] == dish["id"]
    transact(token, lambda s: s["profile"].update(allergens=dish["allergens"]))
    assert not call("tools/get_usual")["dishes"]
