"""Nobody orders before they sign in, add an address and confirm what they eat."""

import pytest
import sqlalchemy as sa

from api.app.catalog import dishes, nearby, restaurants
from api.app.db import accounts, engine, owner_of
from api.tests.conftest import HOME

DISH = "D0001"


def ready(b, **address):
    b.join()
    assert "code" not in b("address", "PUT", **{**HOME, **address})
    b("profile", "PATCH", diet="nonveg", allergens=[], confirmed=True)
    return b


def mcp(client, token, name, **arguments):
    return client.post(
        "/mcp",
        headers={
            "Authorization": "Bearer " + token,
            "Accept": "application/json, text/event-stream",
        },
        json=dict(
            jsonrpc="2.0",
            id=1,
            method="tools/call",
            params=dict(name=name, arguments=arguments),
        ),
    ).json()["result"]


def test_each_step_is_required_before_an_order(browser):
    b = browser()
    b("tools/add_to_cart", dish_id=DISH)

    def order():
        quote = b("previews")
        r = b("chat", text="yes", confirmation_id=quote["confirmation_id"])
        assert (b("state", "GET")["order"] is None) == (r["action"] != "placed")
        return r

    steps = [
        ("SIGN_IN_REQUIRED", b.join),
        ("ADDRESS_REQUIRED", lambda: b("address", "PUT", **HOME)),
        ("PREFERENCES_REQUIRED", lambda: b("profile", "PATCH", confirmed=True)),
    ]
    for code, finish in steps:
        assert b("state", "GET")["needs"] == code
        r = order()
        assert (r["action"], r["setup"]) == ("setup", code)
        finish()
        # The bag survives signing up and every step after it.
        assert b("state", "GET")["cart"]["lines"][0]["id"] == DISH
    assert b("state", "GET")["needs"] is None
    r = order()
    assert r["action"] == "placed"
    assert r["order"]["deliver_to"] == (
        "Flat 4, Lake View, Indiranagar, Bengaluru 560038"
    )


def test_a_guests_own_assistant_cannot_skip_the_steps(browser, client):
    b = browser()
    token = b("token")["token"]
    mcp(client, token, "add_to_cart", dish_id=DISH)
    quote = mcp(client, token, "preview_order")["structuredContent"]
    assert quote["deliver_to"] == "No address yet"
    refused = mcp(
        client, token, "place_order", confirmation_id=quote["confirmation_id"]
    )
    assert not refused["isError"], refused
    assert refused["structuredContent"]["code"] == "SIGN_IN_REQUIRED"


def test_test_identities_still_order_without_signing_in(user):
    _, call, _ = user()
    call("tools/add_to_cart", dish_id=DISH)
    quote = call("tools/preview_order")
    assert quote["deliver_to"] == "Bengaluru centre"
    done = call("tools/place_order", confirmation_id=quote["confirmation_id"])
    assert done["status"] == "PLACED"
    # The marker cannot be asked for by a browser guest.
    assert call("state", "GET")["needs"] is None


def test_a_guest_cannot_claim_to_be_a_test_identity(browser):
    b = browser(sandbox=True)
    b("profile", "PATCH", sandbox=True)
    assert b("state", "GET")["needs"] == "SIGN_IN_REQUIRED"


def test_signing_up_replaces_the_guest_session(browser):
    b = browser()
    old, token = b.cookie, b("token")["token"]
    owner = owner_of(old)
    b.join()
    assert b.cookie != old and owner_of(b.cookie) == owner
    fresh = b.cookie
    for stale in (old, token):
        b.cookie = stale
        assert b.send("GET", "state").status_code == 401
    b.cookie = fresh
    assert b("state", "GET")["email"]


def test_signing_in_brings_the_bag_but_not_what_the_account_avoids(browser):
    first = browser()
    who = first.join()
    first("profile", "PATCH", diet="veg", confirmed=True)
    menu = first("restaurants/R001/menu", "GET")["dishes"]
    safe = next(d for d in menu if d["safe_for_you"])
    unsafe = next(d for d in menu if d["reasons"] == ["DIET"])
    second = browser()
    for d in (safe, unsafe):
        assert "code" not in second("tools/add_to_cart", dish_id=d["id"])
    signed = second("login", **who)
    assert signed["left_out"] == 1
    lines = second("state", "GET")["cart"]["lines"]
    assert [d["id"] for d in lines] == [safe["id"]]
    # An empty guest bag leaves the saved one alone.
    third = browser()
    assert third("login", **who)["left_out"] == 0
    assert third("state", "GET")["cart"]["lines"] == lines


def test_the_address_sets_distance_time_and_the_map(browser):
    b = ready(browser())
    venue = restaurants[dishes[DISH]["restaurant_id"]]
    # Next door to the kitchen, so the trip is shorter than from the centre.
    b("address", "PUT", **{**HOME, "lat": venue["lat"], "lng": venue["lng"]})
    b("tools/add_to_cart", dish_id=DISH)
    bag = b("previews")
    assert bag["eta_breakdown"]["travel"] == 0 and venue["travel"] > 0
    assert bag["eta"] == dishes[DISH]["prep_minutes"]
    found = b("tools/search_restaurants", query=DISH)["dishes"][0]
    assert found["eta"] == bag["eta"] and found["distance_km"] == 0
    near = next(k for k in b("kitchens", "GET")["kitchens"] if k["id"] == venue["id"])
    assert near["distance_km"] == 0
    body = dict(text="yes", confirmation_id=bag["confirmation_id"])
    placed = b("chat", **body)["order"]
    home = [venue["lat"], venue["lng"]]
    path = f"orders/{placed['order_id']}/map"
    assert b(path, "GET")["home"] == home
    # Moving later does not move an order already on its way.
    b("address", "PUT", **HOME)
    assert b(path, "GET")["home"] == home
    # Other people's times are untouched.
    assert nearby(None)[1][DISH]["eta"] == dishes[DISH]["eta"]


def test_changing_the_address_drops_the_held_price(browser):
    b = ready(browser())
    b("tools/add_to_cart", dish_id=DISH)
    quote = b("previews")
    b("address", "PUT", **{**HOME, "line": "Flat 9"})
    r = b("chat", text="yes", confirmation_id=quote["confirmation_id"])
    assert r["action"] == "clarify"
    assert b("state", "GET")["order"] is None


def test_an_address_belongs_to_its_city(browser):
    b = ready(browser())
    b("tools/add_to_cart", dish_id=DISH)
    b("profile", "PATCH", city="Pune")
    state = b("state", "GET")
    assert state["address"] is None and state["needs"] == "ADDRESS_REQUIRED"
    assert state["cart"]["lines"] == []
    # Saving an address in another city moves the account there.
    b("address", "PUT", **HOME)
    assert b("state", "GET")["profile"]["city"] == "Bengaluru"


@pytest.mark.parametrize(
    "wrong",
    [
        dict(pincode="01234"),
        dict(pincode="5600"),
        dict(line="  "),
        dict(city="Atlantis"),
        # A pin in Mumbai for a Bengaluru address.
        dict(lat=19.07, lng=72.87),
    ],
)
def test_bad_addresses_are_refused(browser, wrong):
    b = browser()
    b.join()
    assert b.send("PUT", "address", **{**HOME, **wrong}).status_code == 422
    assert b("state", "GET")["address"] is None


def test_addresses_are_private(browser, user, client):
    b = ready(browser())
    token = b("token")["token"]
    refused = client.put(
        "/api/address", headers={"Authorization": "Bearer " + token}, json=HOME
    )
    assert refused.status_code == 403
    # The profile feeds suggestions, so the address stays out of it.
    assert "Lake View" not in str(b("tools/get_profile"))
    group = b("groups", name="Asha")
    assert "Lake View" in group["deliver_to"]
    _, friend, _ = user()
    seen = friend("groups/join", code=group["join_code"], name="Ravi")
    assert seen["deliver_to"] is None and "Lake View" not in str(seen)


def test_group_hosts_need_an_account_but_friends_do_not(browser):
    host, friend = browser(), browser()
    assert host("groups", name="Asha")["code"] == "SIGN_IN_REQUIRED"
    ready(host)
    group = host("groups", name="Asha")
    friend("groups/join", code=group["join_code"], name="Ravi")
    friend("groups/items", dish_id=DISH, quantity=1)
    host("groups/lock", locked=True)
    quote = host("groups/preview")["quote"]
    # A new address needs a new review.
    host("address", "PUT", **{**HOME, "line": "Flat 9"})
    body = dict(confirmation_id=quote["confirmation_id"])
    assert host("groups/place", **body)["code"] == "CART_CHANGED"
    body = dict(confirmation_id=host("groups/preview")["quote"]["confirmation_id"])
    # Moving away removes the address, so nothing can be sent to the old one.
    host("profile", "PATCH", city="Pune")
    assert host("groups/place", **body)["code"] == "ADDRESS_REQUIRED"
    host("address", "PUT", **{**HOME, "city": "Pune", "lat": 18.512, "lng": 73.874})
    assert host("groups/place", **body)["code"] == "DIFFERENT_CITY"
    host("address", "PUT", **{**HOME, "line": "Flat 9"})
    placed = host("groups/place", **body)
    assert placed["status"] == "ordered"
    assert host("state", "GET")["order"]["deliver_to"].startswith("Flat 9")


def test_new_restrictions_flag_dishes_already_in_the_bag(browser):
    b = ready(browser())
    dish = next(
        d
        for d in dishes.values()
        if "dairy" in d["allergens"]
        and restaurants[d["restaurant_id"]]["is_open"]
        and restaurants[d["restaurant_id"]]["city"] == "Bengaluru"
    )
    b("tools/add_to_cart", dish_id=dish["id"])
    assert b("state", "GET")["conflicts"] == []
    b("profile", "PATCH", allergens=["dairy"], confirmed=True)
    assert b("state", "GET")["conflicts"] == [dish["id"]]
    assert b("previews")["code"] == "BLOCKED"
    # Forgetting preferences means they need confirming again.
    b("profile", "PATCH", allergens=[], confirmed=False)
    assert b("state", "GET")["needs"] == "PREFERENCES_REQUIRED"


def test_existing_accounts_start_unconfirmed(browser):
    b = browser()
    with engine.connect() as conn:
        row = conn.execute(
            sa.select(accounts).where(accounts.c.key == owner_of(b.cookie))
        ).one()
    assert (row.sandbox, row.confirmed, row.address) == (False, False, None)
