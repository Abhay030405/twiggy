"""Durable event replay, PostgreSQL wake-ups and the simulated order ticker."""

import asyncio
import json
import logging
import time
from collections import defaultdict

import psycopg
from fastapi import HTTPException
from sqlalchemy import delete, exists, select, update

from ..db import (
    CHANNEL,
    accounts,
    authenticate,
    emit,
    engine,
    events,
    groups,
    members,
    order_events,
    orders,
    previews,
    sessions,
    turns,
    url,
)

log = logging.getLogger("uvicorn.error")
subscribers = defaultdict(set)
HEARTBEAT = 15
RETAIN = 86400 * 7


def wake(owner=None):
    for key in [owner] if owner else list(subscribers):
        for signal in subscribers.get(key, ()):
            signal.set()


async def listen():
    """Forward commit notifications. Reconnect and wake everyone after a gap."""
    dsn = url.set(drivername="postgresql").render_as_string(hide_password=False)
    while True:
        try:
            async with await psycopg.AsyncConnection.connect(
                dsn, autocommit=True
            ) as conn:
                await conn.execute(f"LISTEN {CHANNEL}")
                wake()
                async for note in conn.notifies():
                    wake(note.payload)
        except psycopg.Error as error:
            log.warning("listener reconnecting: %s", type(error).__name__)
        await asyncio.sleep(1)


def announce(now=None):
    """Persist due order transitions once, in time order, including after restarts."""
    now = now or time.time()
    due = (
        (order_events.c.at <= now)
        & ~order_events.c.announced
        & ~orders.c.cancelled
        & (orders.c.id == order_events.c.order_id)
    )
    with engine.connect() as conn:
        owners = conn.scalars(select(orders.c.owner).where(due).distinct()).all()
    count = 0
    for owner in owners:
        with engine.begin() as conn:
            # Same lock as cancellation, so the reread sees a concurrent cancel.
            conn.execute(
                select(accounts.c.key).where(accounts.c.key == owner).with_for_update()
            )
            rows = conn.execute(
                select(order_events)
                .where(due, orders.c.owner == owner)
                .order_by(order_events.c.at)
            ).all()
            for row in rows:
                conn.execute(
                    update(order_events)
                    .where(
                        order_events.c.order_id == row.order_id,
                        order_events.c.status == row.status,
                    )
                    .values(announced=True)
                )
            emit(
                conn,
                owner,
                *[
                    ("order-status", {"order_id": r.order_id, "status": r.status})
                    for r in rows
                ],
            )
            count += len(rows)
    return count


def prune(now=None):
    """Expire old events, turns, quotes, sessions and unreachable guest accounts."""
    now = now or time.time()
    with engine.begin() as conn:
        conn.execute(delete(events).where(events.c.at < now - RETAIN))
        conn.execute(delete(turns).where(turns.c.started < now - 86400))
        conn.execute(
            delete(previews).where(
                ~previews.c.active, previews.c.expires_at < now - 86400
            )
        )
        conn.execute(delete(groups).where(groups.c.expires_at < now - 86400))
        conn.execute(delete(sessions).where(sessions.c.expires <= now))
        conn.execute(
            delete(accounts).where(
                ~exists().where(members.c.owner == accounts.c.key),
                ~exists().where(sessions.c.owner == accounts.c.key),
            )
        )


async def tick():
    cleaned = None
    while True:
        try:
            await asyncio.to_thread(announce)
            if cleaned is None or time.monotonic() - cleaned > 3600:
                await asyncio.to_thread(prune)
                cleaned = time.monotonic()
        except Exception:
            # Reads derive status from time, so a stalled ticker only delays pushes.
            log.exception("ticker failed")
        await asyncio.sleep(1)


def since(token, cursor):
    with engine.connect() as conn:
        owner = authenticate(conn, token)
        rows = conn.execute(
            select(events)
            .where(events.c.owner == owner, events.c.seq > cursor)
            .order_by(events.c.seq)
            .limit(200)
        ).all()
        # A gap means retention removed history. The state snapshot covers it.
        return [] if rows and rows[0].seq != cursor + 1 else rows


def frame(kind, data, seq):
    return f"id: {seq}\nevent: {kind}\ndata: {json.dumps(data)}\n\n"


async def stream(token, owner, snapshot, cursor):
    """Replay missed events after the cursor, then follow with state snapshots."""
    signal = asyncio.Event()
    subscribers[owner].add(signal)
    previous = None
    try:
        while True:
            signal.clear()
            try:
                value = await asyncio.to_thread(snapshot, token)
                rows = []
                if cursor is not None:
                    rows = await asyncio.to_thread(since, token, cursor)
            except HTTPException:
                yield "event: signed-out\ndata: {}\n\n"
                return
            for row in rows:
                yield frame(row.kind, row.payload, row.seq)
            seq = max([value.pop("seq"), *(r.seq for r in rows)])
            if value != previous:
                yield frame("state", value, seq)
                previous = value
            elif not rows:
                yield ": ping\n\n"
            cursor = seq
            try:
                await asyncio.wait_for(signal.wait(), HEARTBEAT)
            except TimeoutError:
                pass
    finally:
        subscribers[owner].discard(signal)
        if not subscribers[owner]:
            subscribers.pop(owner, None)
