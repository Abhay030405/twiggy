from concurrent.futures import ThreadPoolExecutor

import pytest
import sqlalchemy as sa

from api.app.catalog import dishes, restaurants
from api.app.db import engine, groups


def pick(**wanted):
    """Find an open Bengaluru dish, for example pick(veg_type="nonveg")."""
    return next(
        d
        for d in dishes.values()
        if restaurants[d["restaurant_id"]]["is_open"]
        and restaurants[d["restaurant_id"]]["city"] == "Bengaluru"
        and all(d[k] == v for k, v in wanted.items())
    )


@pytest.fixture
def party(user):
    token, host, _ = user()
    group = host("groups", name="Asha")
    group["host_token"] = token
    _, guest, _ = user(diet="veg")
    # A "code" key means failure to web and MCP clients.
    assert "code" not in group
    assert guest("groups/join", code=group["join_code"], name="Ravi")["total"] == 0
    return host, guest, group


def test_group_order_lifecycle(party, client):
    host, guest, group = party
    meat = pick(veg_type="nonveg")
    veg = pick(veg_type="veg", restaurant_id=meat["restaurant_id"])
    # Dietary rules follow the member, not the host.
    assert guest("groups/items", dish_id=meat["id"], quantity=1)["code"] == "BLOCKED"
    host("groups/items", dish_id=meat["id"], quantity=1)
    shared = guest("groups/items", dish_id=veg["id"], quantity=2)
    assert shared["total"] == meat["price"] + 2 * veg["price"]
    assert [m["subtotal"] for m in shared["members"]] == [
        meat["price"],
        2 * veg["price"],
    ]
    assert host("groups/preview")["code"] == "LOCK_FIRST"
    assert guest("groups/lock", locked=True)["code"] == "HOST_ONLY"
    host("groups/lock", locked=True)
    assert guest("groups/items", dish_id=veg["id"], quantity=1)["code"] == (
        "GROUP_LOCKED"
    )
    assert guest("groups/preview")["code"] == "HOST_ONLY"
    quote = host("groups/preview")["quote"]
    assert guest("state", "GET")["group"]["quote"] is None
    body = dict(
        confirmation_id=quote["confirmation_id"],
        acknowledge_high_value=quote["total"] > 2000,
    )
    assert guest("groups/place", **body)["code"] == "HOST_ONLY"
    with ThreadPoolExecutor(4) as pool:
        placed = list(pool.map(lambda _: host("groups/place", **body), range(4)))
    assert len({p["order"]["order_id"] for p in placed}) == 1
    seen = guest("state", "GET")["group"]
    assert seen["status"] == "ordered" and seen["order"]["status"] == "PLACED"
    # Only the host owns the order.
    oid = seen["order"]["order_id"]
    assert guest("tools/track_order", order_id=oid)["code"] == "NOT_FOUND"
    tracked = host("tools/track_order", order_id=oid)
    assert tracked["shares"][1]["name"] == "Ravi"
    assert sum(s["subtotal"] for s in tracked["shares"]) == tracked["total"]
    # MCP output is checked against its schema, so a gap there fails the call.
    for name in ("track_order", "cancel_order"):
        params = dict(name=name, arguments=dict(order_id=oid))
        result = client.post(
            "/mcp",
            headers={
                "Authorization": "Bearer " + group["host_token"],
                "Accept": "application/json, text/event-stream",
            },
            json=dict(jsonrpc="2.0", id=1, method="tools/call", params=params),
        ).json()["result"]
        assert not result["isError"], result
        assert result["structuredContent"]["shares"] == tracked["shares"]


def test_any_change_cancels_the_group_quote(party):
    host, guest, _ = party
    dish = pick(veg_type="veg")
    guest("groups/items", dish_id=dish["id"], quantity=1)
    host("groups/lock", locked=True)
    quote = host("groups/preview")["quote"]
    host("groups/lock", locked=False)
    guest("groups/items", dish_id=dish["id"], quantity=2)
    host("groups/lock", locked=True)
    stale = host("groups/place", confirmation_id=quote["confirmation_id"])
    assert stale["code"] == "CART_CHANGED"


def test_group_boundaries(party, user):
    host, guest, group = party
    dish = pick(veg_type="veg")
    other = next(
        d
        for d in dishes.values()
        if d["veg_type"] == "veg"
        and d["restaurant_id"] != dish["restaurant_id"]
        and restaurants[d["restaurant_id"]]["is_open"]
        and restaurants[d["restaurant_id"]]["city"] == "Bengaluru"
    )
    host("groups/items", dish_id=dish["id"], quantity=1)
    assert guest("groups/items", dish_id=other["id"], quantity=1)["code"] == (
        "DIFFERENT_RESTAURANT"
    )
    assert host("groups", name="Asha")["code"] == "ALREADY_IN_GROUP"
    _, far, _ = user(city="Pune")
    assert far("groups/join", code=group["join_code"])["code"] == "DIFFERENT_CITY"
    assert far("groups/join", code="not-a-real-code")["code"] == "NOT_FOUND"
    assert far("groups/items", dish_id=dish["id"], quantity=1)["code"] == "NO_GROUP"
    assert far("state", "GET")["group"] is None


def test_expired_and_full_groups_reject_joins(party, user):
    _, _, group = party
    joined = 2
    while joined < 20:
        _, extra, _ = user()
        assert "code" not in extra("groups/join", code=group["join_code"])
        joined += 1
    _, late, _ = user()
    assert late("groups/join", code=group["join_code"])["code"] == "GROUP_FULL"
    with engine.begin() as conn:
        conn.execute(
            groups.update().where(groups.c.id == group["id"]).values(expires_at=1)
        )
    assert late("groups/join", code=group["join_code"])["code"] == "NOT_FOUND"


def test_high_value_group_needs_second_confirmation(party, monkeypatch):
    host, guest, _ = party
    dish = pick(veg_type="veg")
    monkeypatch.setitem(dishes[dish["id"]], "price", 2001)
    guest("groups/items", dish_id=dish["id"], quantity=1)
    host("groups/lock", locked=True)
    quote = host("groups/preview")["quote"]
    first = host("groups/place", confirmation_id=quote["confirmation_id"])
    assert first == {"code": "CONFIRM_AGAIN", "total": 2001}
    second = host(
        "groups/place",
        confirmation_id=quote["confirmation_id"],
        acknowledge_high_value=True,
    )
    assert second["status"] == "ordered"


def test_leaving_removes_lines_and_host_exit_closes(party):
    host, guest, group = party
    dish = pick(veg_type="veg")
    guest("groups/items", dish_id=dish["id"], quantity=1)
    assert guest("groups/leave") == {"left": True}
    after = host("state", "GET")["group"]
    assert after["total"] == 0 and after["restaurant"] is None
    assert host("groups/leave") == {"left": True}
    with engine.connect() as conn:
        assert not conn.scalar(sa.select(groups).where(groups.c.id == group["id"]))
    # Closing frees everyone to start again.
    assert host("groups", name="Asha")["status"] == "open"
