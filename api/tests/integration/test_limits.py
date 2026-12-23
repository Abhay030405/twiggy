from concurrent.futures import ThreadPoolExecutor

from api.app.db import transact
from api.tests.integration.test_account import ready, mcp


def test_token_limits(browser, client):
    b = ready(browser())
    token = b("token")["token"]

    def call(name, **args):
        return mcp(client, token, name, **args)["structuredContent"]

    def preview():
        call("add_to_cart", dish_id="D0001")
        return call("preview_order")["confirmation_id"]

    def place():
        return call("place_order", confirmation_id=key)

    price = call("add_to_cart", dish_id="D0001")["total"]
    key = call("preview_order")["confirmation_id"]

    def limits(hourly=2, daily=price, maximum=price):
        values = {"hourly": hourly, "daily": daily, "maximum": maximum}
        assert b("assistant/limits", "PUT", **values) == values
        assert (
            client.put(
                "/api/assistant/limits",
                json=values,
                headers={"Authorization": "Bearer " + token},
            ).status_code
            == 403
        )

    limits(maximum=price - 1)
    assert place()["code"] == "LIMIT_REACHED"
    limits()
    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(lambda _: place(), range(2)))
    assert results[0]["order_id"] == results[1]["order_id"]
    assert transact(token, lambda s: s["guard"]["spent"]) == price
    key = preview()
    assert "Daily" in place()["message"]
    transact(token, lambda s: s["guard"].update(day="2000-01-01"))
    limits(hourly=1)
    assert "hour" in place()["message"]
    transact(token, lambda s: s["guard"].update(orders=[1]))
    assert place()["total"] == price
    assert b("state", "GET")["profile"]["assistant_limits"]["hourly"] == 1


def test_token_pause(browser, client):
    b = ready(browser())
    b("profile", "PATCH", budget=500, diet="veg")
    token = b("token")["token"]
    other = b("token")["token"]

    def call(name, **args):
        return mcp(client, token, name, **args)["structuredContent"]

    from api.app.catalog import dishes, restaurants

    bad = next(
        d["id"]
        for d in dishes.values()
        if d["veg_type"] == "nonveg"
        and restaurants[d["restaurant_id"]]["city"] == "Bengaluru"
        and restaurants[d["restaurant_id"]]["is_open"]
    )
    for _ in range(5):
        assert call("add_to_cart", dish_id=bad)["code"] == "BLOCKED"
    assert b("state", "GET")["assistant_paused_until"]
    response = client.post(
        "/api/chat",
        headers={"Authorization": "Bearer " + token},
        json={"text": "no dairy"},
    )
    assert response.status_code == 429 and response.json()["code"] == "LIMIT_REACHED"
    assert call("get_profile")["diet"] == "veg"
    for name in ["clear_cart", "create_group_order", "preview_order"]:
        assert call(name)["code"] == "LIMIT_REACHED"
    assert (
        client.post(
            "/api/cart/items",
            headers={"Authorization": "Bearer " + token},
            json={"dish_id": bad},
        ).json()["code"]
        == "LIMIT_REACHED"
    )
    assert mcp(client, other, "clear_cart")["structuredContent"]["lines"] == []
    transact(token, lambda s: s["guard"].update(paused_until=1))
    assert call("clear_cart")["lines"] == []
    assert not b("state", "GET")["assistant_paused_until"]


def test_chat_charge_is_scoped_to_the_turns_token(user):
    token, call, chat = user()
    call("tools/add_to_cart", dish_id="D0001")
    quote = call("previews")
    assert chat("yes", confirmation_id=quote["confirmation_id"])["action"] == "placed"
    assert transact(token, lambda s: s["guard"]["spent"]) == quote["total"]


def test_combined_limit_is_atomic(browser, client):
    b = ready(browser())
    token = b("token")["token"]

    def call(name, **args):
        return mcp(client, token, name, **args)["structuredContent"]

    menu = call("search_restaurants", limit=50)["dishes"]
    a = menu[0]
    other = next(d for d in menu if d["restaurant_id"] != a["restaurant_id"])
    call("add_to_cart", dish_id=a["id"])
    call("add_to_cart", dish_id=other["id"], separate_kitchen=True)
    quote = call("preview_order")
    b("assistant/limits", "PUT", maximum=quote["total"] - 1)
    assert (
        call(
            "place_order",
            confirmation_id=quote["confirmation_id"],
            acknowledge_high_value=True,
        )["code"]
        == "LIMIT_REACHED"
    )
    assert b("state", "GET")["order"] is None
    assert len(call("view_cart")["lines"]) == 2
    assert "spent" not in transact(token, lambda s: s["guard"])
