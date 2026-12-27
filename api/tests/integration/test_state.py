"""PostgreSQL behaviour: migration, constraints, events, retries and preferences."""

import asyncio
import json
import os
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace

import pytest
import sqlalchemy as sa
from sqlalchemy.exc import IntegrityError

from api.app import events as stream
from api.app import main
from api.app.db import (
    cart_items,
    engine,
    order_events,
    orders,
    owner_of,
    transact,
)
from api.app.db import events as event_rows


def rows(token):
    with engine.connect() as conn:
        return conn.execute(
            sa.select(event_rows)
            .where(event_rows.c.owner == owner_of(token))
            .order_by(event_rows.c.seq)
        ).all()


def order(call):
    call("tools/add_to_cart", dish_id="D0001")
    quote = call("tools/preview_order")
    return call("tools/place_order", confirmation_id=quote["confirmation_id"])


def test_migration_keeps_profiles_quotes_and_orders():
    name = "upgrade_check"
    url = engine.url.set(database=name)
    with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
        conn.execute(sa.text(f"DROP DATABASE IF EXISTS {name}"))
        conn.execute(sa.text(f"CREATE DATABASE {name}"))
    env = dict(os.environ, DATABASE_URL=url.render_as_string(hide_password=False))
    env["PYTHONPATH"] = "api"

    def alembic(*args):
        subprocess.run(
            [sys.executable, "-m", "alembic", *args],
            env=env,
            cwd=Path(__file__).parents[3],
            check=True,
            capture_output=True,
        )

    alembic("upgrade", "001")
    line = {"id": "D0001", "restaurant_id": "R001", "price": 343, "quantity": 2}
    quote = dict(
        lines=[line], total=686, version=4, confirmation_id="cnf_a", expires_at=9e9
    )
    done = dict(
        quote,
        confirmation_id="cnf_b",
        order_id="ord_b",
        timeline={"PLACED": 1.0, "ACCEPTED": 21.0},
        cancelled=True,
        reason="changed mind",
    )
    state = dict(
        profile={"city": "Bengaluru", "diet": "veg", "allergens": [], "budget": 5},
        cart={"D0001": 2},
        version=4,
        quote=quote,
        orders={"ord_b": done},
    )
    other = create_engine_for(url)
    with other.begin() as conn:
        for key, value in (("a", state), ("b", dict(state, quote=None, orders={}))):
            conn.execute(
                sa.text("INSERT INTO accounts VALUES (:k, CAST(:s AS json))"),
                dict(k=key, s=json.dumps(value)),
            )
    alembic("upgrade", "head")
    from api.app.db import load

    with other.connect() as conn:
        a, b = load(conn, "a", False), load(conn, "b", False)
    other.dispose()
    assert a["cart"] == {"D0001": 2} and a["quote"] == quote and a["version"] == 4
    assert a["orders"]["ord_b"] == done
    # An unquoted cart cannot be rebuilt, so its version moves on.
    assert b["cart"] == {} and b["version"] == 5


def create_engine_for(url):
    return sa.create_engine(url)


def test_database_rejects_mixed_restaurants_and_bad_quantities(user):
    token, call, _ = user()
    call("tools/add_to_cart", dish_id="D0001")
    owner = owner_of(token)
    bad = [("D0100", "R004", 1), ("D0002", "R001", 21), ("D0002", "R001", 0)]
    for dish, venue, quantity in bad:
        with pytest.raises(IntegrityError), engine.begin() as conn:
            conn.execute(
                cart_items.insert().values(
                    owner=owner,
                    dish_id=dish,
                    restaurant_id=venue,
                    quantity=quantity,
                    position=9,
                )
            )


def test_quote_can_authorize_only_one_order(user):
    token, call, _ = user()
    placed = order(call)
    with pytest.raises(IntegrityError), engine.begin() as conn:
        row = conn.execute(
            sa.select(orders).where(orders.c.id == placed["order_id"])
        ).one()
        conn.execute(orders.insert().values(row._asdict() | {"id": "ord_copy"}))


def test_parallel_checkout_of_one_cart_yields_one_order(user):
    token, call, _ = user()
    call("tools/add_to_cart", dish_id="D0001")

    def attempt(_):
        quote = call("tools/preview_order")
        if "code" in quote:
            return None
        return call("tools/place_order", confirmation_id=quote["confirmation_id"]).get(
            "order_id"
        )

    with ThreadPoolExecutor(8) as pool:
        placed = {x for x in pool.map(attempt, range(16)) if x}
    assert len(placed) == 1
    assert len(transact(token, lambda s: s["orders"], False)) == 1


def test_parallel_adds_are_not_lost(user):
    token, call, _ = user()
    with ThreadPoolExecutor(8) as pool:
        list(pool.map(lambda _: call("tools/add_to_cart", dish_id="D0001"), range(10)))
    assert call("cart", "GET")["lines"][0]["quantity"] == 10
    assert [r.seq for r in rows(token)] == list(range(1, 11))


def test_ticker_announces_each_stage_once_after_restart(user):
    token, call, _ = user()
    placed = order(call)
    late = placed["timeline"]["DELIVERED"] + 1
    # Two workers racing after an outage must not repeat a transition.
    with ThreadPoolExecutor(2) as pool:
        list(pool.map(lambda _: stream.announce(late), range(2)))
    seen = [r.payload["status"] for r in rows(token) if r.kind == "order-status"]
    assert seen == [
        "PLACED",
        "ACCEPTED",
        "PREPARING",
        "OUT_FOR_DELIVERY",
        "DELIVERED",
    ]


def test_cancelled_order_stays_cancelled(user):
    token, call, _ = user()
    placed = order(call)
    call("tools/cancel_order", order_id=placed["order_id"])
    stream.announce(placed["timeline"]["DELIVERED"] + 1)
    seen = [r.payload["status"] for r in rows(token) if r.kind == "order-status"]
    assert seen == ["PLACED", "CANCELLED"]


def test_cancellation_closes_exactly_when_preparation_starts(user, monkeypatch):
    token, call, _ = user()
    placed = order(call)
    at = placed["timeline"]["PREPARING"]
    clock = SimpleNamespace(time=lambda: at)
    monkeypatch.setattr("api.app.cart.time", clock)
    late = call("tools/cancel_order", order_id=placed["order_id"])
    assert late == {"code": "TOO_LATE"}


def read(token, cursor, frames):
    async def collect():
        source = stream.stream(token, owner_of(token), main.full_state, cursor)
        result = []
        async for item in source:
            result.append(item)
            if len(result) == frames:
                break
        await source.aclose()
        return result

    return asyncio.run(collect())


def test_stream_replays_missed_events_in_order(user):
    token, call, _ = user()
    call("tools/add_to_cart", dish_id="D0001")
    call("tools/preview_order")
    fresh = read(token, None, 1)
    assert "event: state" in fresh[0] and fresh[0].startswith("id: 2\n")
    replay = read(token, 0, 3)
    assert [f.split("\n")[1] for f in replay] == [
        "event: cart-updated",
        "event: confirm-required",
        "event: state",
    ]
    assert len(read(token, 2, 1)) == 1


def test_stream_ends_after_sign_out(user):
    from api.app.auth import revoke

    token, _, _ = user()
    owner = owner_of(token)

    async def follow():
        source = stream.stream(token, owner, main.full_state, None)
        first = await anext(source)
        revoke(token)
        stream.wake(owner)
        second = await asyncio.wait_for(anext(source), 5)
        await source.aclose()
        return first, second

    first, second = asyncio.run(follow())
    assert "event: state" in first and "event: signed-out" in second
    assert owner not in stream.subscribers


def test_commit_notification_wakes_a_listener(user):
    token, call, _ = user()
    owner = owner_of(token)

    async def follow():
        listener = asyncio.create_task(stream.listen())
        signal = asyncio.Event()
        stream.subscribers[owner].add(signal)
        await asyncio.wait_for(signal.wait(), 5)  # Connected.
        signal.clear()
        started = time.monotonic()
        await asyncio.to_thread(call, "tools/add_to_cart", dish_id="D0001")
        await asyncio.wait_for(signal.wait(), 2)
        listener.cancel()
        stream.subscribers.pop(owner, None)
        return time.monotonic() - started

    assert asyncio.run(follow()) < 2


def test_failed_turn_can_be_retried(client, user, monkeypatch):
    token, call, _ = user()

    async def broken(*_):
        raise main.HTTPException(502, "Tool failed")

    body = {"text": "dosa", "turn_id": "t1"}
    headers = {"Authorization": "Bearer " + token}
    with monkeypatch.context() as patch:
        patch.setattr("api.app.agent.stream.chat", broken)
        assert client.post("/api/chat", headers=headers, json=body).status_code == 502
    assert client.post("/api/chat", headers=headers, json=body).json()["action"] == (
        "preview"
    )


def test_prune_removes_only_unreachable_guests(user):
    kept, _, _ = user()
    gone, call, _ = user()
    order(call)
    owner = owner_of(gone)
    from api.app.db import accounts, digest, sessions

    with engine.begin() as conn:
        conn.execute(
            sessions.update().where(sessions.c.key == digest(gone)).values(expires=1)
        )
    stream.prune()
    assert owner_of(kept)
    with engine.connect() as conn:
        assert not conn.scalar(sa.select(accounts.c.key).where(accounts.c.key == owner))
        assert not conn.scalar(sa.select(orders.c.id).where(orders.c.owner == owner))
        orphans = sa.select(order_events.c.order_id).where(
            order_events.c.order_id.not_in(sa.select(orders.c.id))
        )
        assert not conn.scalar(orphans)


def test_preferences_edit_in_place_and_only_from_the_web(client, user):
    web = {"X-Twiggy": "web"}
    body = {"diet": "nonveg", "allergens": ["peanut"]}
    client.cookies.clear()
    assert client.post("/api/session", headers=web, json=body).is_success
    client.post("/api/tools/add_to_cart", headers=web, json={"dish_id": "D0001"})
    edited = client.patch("/api/profile", headers=web, json={"allergens": []}).json()
    assert edited["allergens"] == []
    state = client.get("/api/state").json()
    assert state["cart"]["total"] == 343 and state["quote"] is None
    # Moving city empties the bag because no dish can be delivered there.
    client.patch("/api/profile", headers=web, json={"city": "Pune"})
    assert client.get("/api/state").json()["cart"]["lines"] == []
    assert client.patch(
        "/api/profile", headers=web, json={"city": "x"}
    ).status_code == (422)
    client.cookies.clear()
    token, _, _ = user(allergens=["peanut"])
    refused = client.patch(
        "/api/profile",
        headers={"Authorization": "Bearer " + token},
        json={"allergens": []},
    )
    assert refused.status_code == 403


def test_request_limits_do_not_leak_into_the_next_request(user):
    _, _, chat = user()
    assert chat("dosa under 10")["action"] == "no_match"
    assert chat("dosa under 900")["action"] == "preview"
    _, call, chat = user()
    r = chat("veg dosa")
    assert r["action"] == "preview"
    assert chat("yes", reply_to=r["turn_id"])["action"] == "placed"
    assert "request_diet" not in call("tools/get_profile")


@pytest.mark.parametrize(
    "text,quantity", [("make it three", 3), ("make it 4", 4), ("ek aur", 2)]
)
def test_quantity_edits(user, text, quantity):
    _, _, chat = user()
    assert chat("dosa")["action"] == "preview"
    assert chat(text)["quote"]["lines"][0]["quantity"] == quantity


@pytest.mark.parametrize(
    "text,quantity",
    [
        ("order 12 kadai paneer", 12),
        ("get 3 x masala dosa", 3),
        ("2 plates veg biryani", 2),
        ("order 300 rs ka dosa", 1),
    ],
)
def test_count_before_a_longer_dish_name(user, text, quantity):
    _, _, chat = user()
    r = chat(text)
    assert r["action"] == "preview", r
    assert r["quote"]["lines"][0]["quantity"] == quantity


def test_do_is_a_number_before_a_dish_and_a_verb_elsewhere(user):
    _, _, chat = user()
    r = chat("do dosa")
    assert r["quote"]["lines"][0]["quantity"] == 2
    assert chat("order kar do", reply_to=r["turn_id"])["action"] == "placed"
