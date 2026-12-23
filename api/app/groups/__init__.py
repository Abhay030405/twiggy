"""Shared group orders. Members edit only their own lines and the host checks out.

Lock order is always the group row, then member accounts sorted by key.
"""

import secrets
import time

from pydantic import BaseModel, Field
from sqlalchemy import delete, insert, select, update

from ..assistants import denied, paused
from ..audit import record
from ..cart import destination, missing, offsets, status
from ..catalog import dishes, nearby, restaurants
from ..db import (
    accounts,
    authenticate,
    digest,
    emit,
    engine,
    group_items,
    group_members,
    groups,
    insert_order,
    load,
    sessions,
)
from ..policy import violations

LIFETIME = 7200
MAX_MEMBERS = 20


class Name(BaseModel):
    name: str = Field(default="Guest", min_length=1, max_length=40)


class Join(Name):
    code: str = Field(min_length=10, max_length=64)


class Item(BaseModel):
    dish_id: str = Field(max_length=16)
    quantity: int = Field(ge=0, le=20)


class Lock(BaseModel):
    locked: bool


class Place(BaseModel):
    confirmation_id: str = Field(max_length=64)
    acknowledge_high_value: bool = False


def find(conn, owner, lock=False):
    query = (
        select(groups)
        .join(group_members, group_members.c.group_id == groups.c.id)
        .where(group_members.c.owner == owner, groups.c.expires_at > time.time())
        .order_by(group_members.c.joined.desc())
        .limit(1)
    )
    return conn.execute(query.with_for_update(of=groups) if lock else query).first()


def lock_accounts(conn, keys):
    conn.execute(
        select(accounts.c.key)
        .where(accounts.c.key.in_(keys))
        .order_by(accounts.c.key)
        .with_for_update()
    )


def people(conn, group):
    return conn.execute(
        select(group_members, accounts.c.profile)
        .join(accounts, accounts.c.key == group_members.c.owner)
        .where(group_members.c.group_id == group.id)
        .order_by(accounts.c.key)
    ).all()


def conflicts(profile, dish):
    # Personal request limits belong to that member's own cart, not the shared one.
    lasting = {k: profile[k] for k in ("city", "diet", "allergens")}
    return violations(lasting, dish, restaurants[dish["restaurant_id"]])


def view(conn, group, viewer):
    items = conn.execute(
        select(group_items)
        .where(group_items.c.group_id == group.id)
        .order_by(group_items.c.dish_id)
    ).all()
    members = []
    for person in sorted(people(conn, group), key=lambda p: p.joined):
        lines = [
            dict(dishes[i.dish_id], quantity=i.quantity)
            for i in items
            if i.owner == person.owner
        ]
        members.append(
            dict(
                name=person.name,
                you=person.owner == viewer,
                host=person.owner == group.host,
                lines=lines,
                subtotal=sum(d["price"] * d["quantity"] for d in lines),
                # Name the conflicting dish without exposing the member's profile.
                blocked=[d["id"] for d in lines if conflicts(person.profile, d)],
            )
        )
    lines = [d for m in members for d in m["lines"]]
    host = load(conn, group.host, False)
    venue = nearby(host["address"])[0].get(group.restaurant_id, {})
    prep = max((d["prep_minutes"] for d in lines), default=0)
    travel = venue.get("travel", 0) if lines else 0
    order = None
    if group.order_id:
        placed = status(host["orders"][group.order_id])
        order = {k: placed[k] for k in ("order_id", "status", "total", "eta")}
    return dict(
        id=group.id,
        # Results use a plain "code" key only for errors.
        join_code=group.code,
        city=group.city,
        restaurant=venue.get("name"),
        status=group.status,
        version=group.version,
        expires_at=group.expires_at,
        members=members,
        total=sum(m["subtotal"] for m in members),
        eta=prep + travel,
        eta_breakdown=dict(
            prep=prep, travel=travel, distance_km=venue.get("distance_km", 0)
        ),
        is_host=viewer == group.host,
        # Friends who join by link never see the host's address.
        deliver_to=destination(host) if viewer == group.host else None,
        quote=group.quote if viewer == group.host else None,
        order=order,
    )


def current(token):
    with engine.connect() as conn:
        owner = authenticate(conn, token)
        group = find(conn, owner)
        return view(conn, group, owner) if group else None


def changed(conn, group, roster, **values):
    """Bump the version, drop any quote and tell every member."""
    values.setdefault("quote", None)
    conn.execute(
        update(groups)
        .where(groups.c.id == group.id)
        .values(version=groups.c.version + 1, **values)
    )
    for person in roster:
        emit(conn, person.owner, ("group-updated", {"group_id": group.id}))


def command(token, fn, action, args):
    with engine.begin() as conn:
        owner = authenticate(conn, token)
        group = find(conn, owner, lock=True)
        if not group:
            result = {"code": "NO_GROUP"}
            record(conn, owner, token, action, args, result)
            return result
        lock_accounts(conn, [p.owner for p in people(conn, group)])
        result = fn(conn, owner, group, people(conn, group))
        record(conn, owner, token, action, args, result)
        if result:
            return result
        group = conn.execute(select(groups).where(groups.c.id == group.id)).first()
        return view(conn, group, owner)


def busy(conn, owner):
    group = find(conn, owner)
    return bool(group) and group.status != "ordered"


def create(token, name):
    with engine.begin() as conn:
        owner = authenticate(conn, token)
        result = _create(conn, owner, token, name)
        record(conn, owner, token, "create_group_order", [name], result)
        return result


def _create(conn, owner, token, name):
    # The account lock serializes simultaneous create and join calls.
    host = load(conn, owner, True)
    guard = conn.scalar(select(sessions.c.guard).where(sessions.c.key == digest(token)))
    if guard is None:
        return {"code": "SCOPE_REQUIRED"}
    if stop := denied(guard, "create_group_order") or paused(guard):
        return stop
    if need := missing(host):
        return {"code": need}
    profile = host["profile"]
    if busy(conn, owner):
        return {"code": "ALREADY_IN_GROUP"}
    now = time.time()
    gid = "grp_" + secrets.token_hex(8)
    conn.execute(
        insert(groups).values(
            id=gid,
            code=secrets.token_urlsafe(16),
            host=owner,
            city=profile["city"],
            status="open",
            expires_at=now + LIFETIME,
        )
    )
    conn.execute(
        insert(group_members).values(group_id=gid, owner=owner, name=name, joined=now)
    )
    emit(conn, owner, ("group-updated", {"group_id": gid}))
    return view(conn, find(conn, owner), owner)


def join(token, code, name):
    with engine.begin() as conn:
        owner = authenticate(conn, token)
        result = _join(conn, owner, token, code, name)
        record(conn, owner, token, "group_join", [code, name], result)
        return result


def _join(conn, owner, token, code, name):
    group = conn.execute(
        select(groups)
        .where(groups.c.code == code, groups.c.expires_at > time.time())
        .with_for_update()
    ).first()
    if not group:
        return {"code": "NOT_FOUND"}
    roster = people(conn, group)
    if any(p.owner == owner for p in roster):
        return view(conn, group, owner)
    if group.status != "open":
        return {"code": "GROUP_LOCKED"}
    if len(roster) >= MAX_MEMBERS:
        return {"code": "GROUP_FULL"}
    lock_accounts(conn, [owner, *(p.owner for p in roster)])
    if load(conn, owner, False)["profile"]["city"] != group.city:
        return {"code": "DIFFERENT_CITY", "city": group.city}
    if busy(conn, owner):
        return {"code": "ALREADY_IN_GROUP"}
    conn.execute(
        insert(group_members).values(
            group_id=group.id, owner=owner, name=name, joined=time.time()
        )
    )
    changed(conn, group, people(conn, group))
    return view(conn, find(conn, owner), owner)


def venue_left(conn, gid):
    left = conn.scalar(
        select(group_items.c.dish_id).where(group_items.c.group_id == gid).limit(1)
    )
    return dishes[left]["restaurant_id"] if left else None


def set_item(token, dish_id, quantity):
    def apply(conn, owner, group, roster):
        if group.status != "open":
            return {"code": "GROUP_LOCKED"}
        dish = dishes.get(dish_id.upper())
        if not dish:
            return {"code": "NOT_FOUND"}
        if quantity:
            profile = next(p.profile for p in roster if p.owner == owner)
            if reasons := conflicts(profile, dish):
                return dict(code="BLOCKED", reasons=reasons)
            if group.restaurant_id not in (None, dish["restaurant_id"]):
                return {"code": "DIFFERENT_RESTAURANT"}
        conn.execute(
            delete(group_items).where(
                group_items.c.group_id == group.id,
                group_items.c.owner == owner,
                group_items.c.dish_id == dish["id"],
            )
        )
        if quantity:
            conn.execute(
                insert(group_items).values(
                    group_id=group.id,
                    owner=owner,
                    dish_id=dish["id"],
                    quantity=quantity,
                )
            )
        changed(conn, group, roster, restaurant_id=venue_left(conn, group.id))

    return command(token, apply, "group_item", [dish_id, quantity])


def set_lock(token, locked):
    def apply(conn, owner, group, roster):
        if owner != group.host:
            return {"code": "HOST_ONLY"}
        if group.status == "ordered":
            return {"code": "GROUP_LOCKED"}
        changed(conn, group, roster, status="locked" if locked else "open")

    return command(token, apply, "group_lock", locked)


def leave(token):
    def apply(conn, owner, group, roster):
        if group.status == "locked" and owner != group.host:
            return {"code": "GROUP_LOCKED"}
        if owner == group.host and group.status != "ordered":
            conn.execute(delete(groups).where(groups.c.id == group.id))
            for person in roster:
                emit(conn, person.owner, ("group-updated", {"group_id": group.id}))
            return {"left": True}
        conn.execute(
            delete(group_members).where(
                group_members.c.group_id == group.id, group_members.c.owner == owner
            )
        )
        if group.status == "open":
            changed(conn, group, roster, restaurant_id=venue_left(conn, group.id))
        else:
            emit(conn, owner, ("group-updated", {"group_id": group.id}))
        return {"left": True}

    return command(token, apply, "group_leave", {})


def problem(conn, group, basket):
    host = load(conn, group.host, False)
    if need := missing(host):
        return {"code": need}
    if host["profile"]["city"] != group.city:
        return {"code": "DIFFERENT_CITY", "city": group.city}
    if basket["status"] != "locked":
        return {"code": "LOCK_FIRST"}
    if not basket["total"]:
        return {"code": "EMPTY_CART"}
    names = [m["name"] for m in basket["members"] if m["blocked"]]
    if names:
        return {"code": "BLOCKED", "reasons": ["Conflict for " + n for n in names]}
    return None


def preview(token):
    def apply(conn, owner, group, roster):
        if owner != group.host:
            return {"code": "HOST_ONLY"}
        basket = view(conn, group, owner)
        if issue := problem(conn, group, basket):
            return issue
        quote = dict(
            confirmation_id="cnf_" + secrets.token_hex(16),
            version=group.version,
            total=basket["total"],
            eta=basket["eta"],
            deliver_to=basket["deliver_to"],
            expires_at=time.time() + 300,
            requires_high_value_ack=basket["total"] > 2000,
        )
        # A quote does not edit the group, so the version stays put.
        conn.execute(update(groups).where(groups.c.id == group.id).values(quote=quote))
        emit(conn, owner, ("group-updated", {"group_id": group.id}))

    return command(token, apply, "group_preview", {})


def place(token, confirmation_id, acknowledge_high_value=False):
    def apply(conn, owner, group, roster):
        if owner != group.host:
            return {"code": "HOST_ONLY"}
        quote = group.quote
        if not quote or quote["confirmation_id"] != confirmation_id:
            return {"code": "CART_CHANGED"}
        if group.order_id:
            return None  # A retry returns the order already placed.
        if quote["expires_at"] <= time.time():
            return {"code": "PREVIEW_EXPIRED"}
        basket = view(conn, group, owner)
        if issue := problem(conn, group, basket):
            return issue
        held = "version", "total", "eta", "deliver_to"
        if any(quote.get(k) != basket[k] for k in held):
            return {"code": "CART_CHANGED"}
        if basket["total"] > 2000 and not acknowledge_high_value:
            return {"code": "CONFIRM_AGAIN", "total": basket["total"]}
        merged = {}
        for member in basket["members"]:
            for line in member["lines"]:
                row = merged.setdefault(line["id"], dict(line, quantity=0))
                row["quantity"] += line["quantity"]
        now = time.time()
        order = dict(
            quote,
            order_id="ord_" + secrets.token_hex(8),
            group_id=group.id,
            lines=list(merged.values()),
            shares=[
                dict(name=m["name"], subtotal=m["subtotal"]) for m in basket["members"]
            ],
            eta_breakdown=basket["eta_breakdown"],
            deliver_to=basket["deliver_to"],
            timeline={k: now + v for k, v in offsets(basket).items()},
        )
        if a := load(conn, owner, False)["address"]:
            order["home"] = [a["lat"], a["lng"]]
        insert_order(conn, owner, order)
        emit(
            conn,
            owner,
            ("order-status", {"order_id": order["order_id"], "status": "PLACED"}),
        )
        changed(
            conn,
            group,
            roster,
            quote=quote,
            status="ordered",
            order_id=order["order_id"],
        )

    return command(
        token, apply, "group_place", [confirmation_id, acknowledge_high_value]
    )
