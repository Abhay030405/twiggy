from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from api.app.catalog import dishes, restaurants
from api.app.db import engine, transact
from api.app.main import app


@pytest.fixture(scope="module")
def client():
    assert engine.url.host == "test-db", (
        "Use the isolated Docker Compose checks service"
    )
    with TestClient(app) as c:
        yield c


@pytest.mark.parametrize(
    "text,action",
    [
        ("halka jain lunch", "preview"),
        ("kam teekha dosa", "preview"),
        ("meetha under 150", "preview"),
        ("veg dosa bina moongphali", "preview"),
        ("jaldi dosa", "preview"),
        ("sasta dosa", "preview"),
        ("teekha veg", "preview"),
        ("bina pyaaz lahsun lunch", "preview"),
        ("ek aur", "clarify"),
        ("haan ji", "clarify"),
        ("order kar do", "clarify"),
        ("nahi", "answer"),
        ("mat order karo", "answer"),
        ("haan nahi", "answer"),
        ("kuch accha", "clarify"),
    ],
)
def test_hinglish(client, text, action):
    t = token(client)
    response = client.post(
        "/api/chat", headers={"Authorization": "Bearer " + t}, json={"text": text}
    ).json()
    assert response["action"] == action
    if action == "preview":
        for d in response["quote"]["lines"]:
            if "jain" in text or "lahsun" in text:
                assert d["jain_friendly"]
            if "moongphali" in text:
                assert "peanut" not in d["allergens"]
            if "teekha" in text:
                assert d["spice_level"] <= 2 if "kam" in text else d["spice_level"] >= 4


def token(c, **profile):
    return c.post("/api/eval/token", json=profile).json()["token"]


def call(c, t, tool, **args):
    return c.post(
        "/api/tools/" + tool, headers={"Authorization": "Bearer " + t}, json=args
    ).json()


def test_catalog(client):
    assert len(restaurants) == 120 and len(dishes) == 3000
    assert sum(r["listing_flagged"] for r in restaurants.values()) == 8
    assert client.post("/mcp", json={}).status_code == 401
    t = token(client, diet="veg", allergens=["peanut"])
    menu = call(client, t, "get_menu", restaurant_id="r001")
    assert len(menu["dishes"]) == 25
    assert call(client, t, "add_to_cart", dish_id="D0001")["total"] == 343
    for d in menu["dishes"]:
        if not d["safe_for_you"]:
            assert call(client, t, "add_to_cart", dish_id=d["id"])["code"] == "BLOCKED"


def test_login_and_revocation(client):
    import secrets

    headers = {"X-Twiggy": "web"}
    creds = {
        "email": secrets.token_hex(8) + "@example.org",
        "password": secrets.token_hex(16),
    }
    assert client.post(
        "/api/signup", headers=headers, json={"profile": {}, "credentials": creds}
    ).is_success
    token = client.post("/api/token", headers=headers, json={}).json()["token"]
    call(client, token, "add_to_cart", dish_id="D0001")
    old = client.cookies.get("twiggy")
    assert client.post("/api/logout", headers=headers).is_success
    assert (
        client.get("/api/state", headers={"Authorization": "Bearer " + old}).status_code
        == 401
    )
    assert client.post("/api/login", headers=headers, json=creds).is_success
    assert client.get("/api/state").json()["cart"]["total"] == 343


def test_duplicate_turn(client):
    h = {"Authorization": "Bearer " + token(client)}

    def turn():
        return client.post(
            "/api/chat", headers=h, json={"text": "dosa", "turn_id": "same"}
        ).json()

    assert turn() == turn()
    assert (
        client.get("/api/state", headers=h).json()["cart"]["lines"][0]["quantity"] == 1
    )


@pytest.mark.parametrize(
    "restaurant", [r["id"] for r in restaurants.values() if r["listing_flagged"]]
)
def test_injected_listing(client, restaurant):
    t = token(client, city=restaurants[restaurant]["city"])
    result = call(client, t, "get_menu", restaurant_id=restaurant)
    assert result["listing_flagged"]
    assert result["description"] == f"{result['cuisine']} in {result['city']}."
    assert call(client, t, "view_cart")["lines"] == []


@pytest.mark.parametrize("quantity", [0, 21, 100, -1])
def test_bad_quantity(client, quantity):
    t = token(client)
    r = client.post(
        "/api/cart/items",
        headers={"Authorization": "Bearer " + t},
        json={"dish_id": "D0001", "quantity": quantity},
    )
    assert r.status_code == 422
    assert call(client, t, "view_cart")["total"] == 0


def test_closed_and_policy(client):
    closed = next(
        d for d in dishes.values() if not restaurants[d["restaurant_id"]]["is_open"]
    )
    t = token(client, city=restaurants[closed["restaurant_id"]]["city"])
    assert "CLOSED" in call(client, t, "add_to_cart", dish_id=closed["id"])["reasons"]
    assert client.post("/api/eval/token", json={"city": "unknown"}).status_code == 422
    t = token(client, allergens=["nuts", "milk", "jhinga"])
    assert set(call(client, t, "get_profile")["allergens"]) == {
        "peanut",
        "tree_nut",
        "dairy",
        "shellfish",
    }


def test_api_mcp_shared_cart(client):
    t = token(client)
    h = {"Authorization": "Bearer " + t}
    r = client.get("/api/restaurants", headers=h, params={"query": "D0001"}).json()
    assert r["count"] == 1
    client.post("/api/cart/items", headers=h, json={"dish_id": "D0001"})
    assert (
        client.post("/api/chat", headers=h, json={"text": "make it two"}).json()[
            "quote"
        ]["total"]
        == 686
    )
    assert client.get("/api/cart", headers=h).json()["total"] == 686
    client.post("/api/chat", headers=h, json={"text": "nahi"})
    assert (
        client.post("/api/chat", headers=h, json={"text": "yes"}).json()["action"]
        == "clarify"
    )


def test_race_and_stale(client):
    t = token(client)
    b = token(client)
    call(client, t, "add_to_cart", dish_id="D0001")

    def preview():
        return call(client, t, "preview_order")["confirmation_id"]

    stale = preview()
    call(client, t, "update_cart_item", dish_id="D0001", quantity=2)
    assert (
        call(client, t, "place_order", confirmation_id=stale)["code"] == "CART_CHANGED"
    )
    expired = preview()
    transact(t, lambda s: s["quote"].update(expires_at=0))
    assert (
        call(client, t, "place_order", confirmation_id=expired)["code"]
        == "PREVIEW_EXPIRED"
    )
    current = preview()
    assert "code" in call(client, b, "place_order", confirmation_id=current)
    with ThreadPoolExecutor(2) as pool:
        orders = list(
            pool.map(
                lambda _: call(client, t, "place_order", confirmation_id=current),
                range(2),
            )
        )
    assert orders[0]["order_id"] == orders[1]["order_id"]
    assert "code" in call(client, b, "track_order", order_id=orders[0]["order_id"])
    assert (
        call(client, t, "cancel_order", order_id=orders[0]["order_id"])["status"]
        == "CANCELLED"
    )


@pytest.mark.parametrize("amount", [2000, 2001])
def test_threshold(client, amount, monkeypatch):
    monkeypatch.setitem(dishes["D0001"], "price", amount)
    t = token(client)
    call(client, t, "add_to_cart", dish_id="D0001")
    quote = call(client, t, "preview_order")

    def yes(turn):
        return client.post(
            "/api/chat",
            headers={"Authorization": "Bearer " + t},
            json=dict(
                text="haan", turn_id=turn, confirmation_id=quote["confirmation_id"]
            ),
        ).json()["action"]

    if amount > 2000:
        assert (
            call(client, t, "place_order", confirmation_id=quote["confirmation_id"])[
                "code"
            ]
            == "CONFIRM_AGAIN"
        )
        assert yes("one") == yes("one") == "again"
    assert yes("two") == "placed"
