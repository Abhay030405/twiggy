"""PostgreSQL state. Commands see one account as a dict; this module maps it to rows."""

import copy
import hashlib
import os
import secrets
import time
from pathlib import Path

from fastapi import HTTPException
from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    CheckConstraint,
    Column,
    Double,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    MetaData,
    String,
    Table,
    UniqueConstraint,
    create_engine,
    delete,
    func,
    insert,
    select,
    text,
    update,
)
from sqlalchemy.engine import URL, make_url

CHANNEL = "twiggy_events"


def database_url():
    if path := os.getenv("DATABASE_URL_FILE"):
        url = make_url(Path(path).read_text().strip())
    elif configured := os.getenv("DATABASE_URL"):
        url = make_url(configured)
    elif password := os.getenv("PGPASSWORD"):
        url = URL.create(
            "postgresql+psycopg",
            username="twiggy",
            password=password,
            host=os.getenv("PGHOST", "db"),
            port=5432,
            database="twiggy",
        )
    else:
        raise RuntimeError(
            "PostgreSQL configuration missing. Start with docker compose up --build."
        )
    # A hosted deployment (Render) opts in to its managed database explicitly.
    # Without the flag only the Compose services are accepted, so a stray
    # DATABASE_URL can never point local tests at someone else's database.
    managed = os.getenv("TWIGGY_MANAGED_DB") == "1"
    if managed and url.drivername in {"postgres", "postgresql"}:
        url = url.set(drivername="postgresql+psycopg")
    if url.drivername != "postgresql+psycopg" or not (
        url.host in {"db", "test-db"} or (managed and url.host)
    ):
        raise RuntimeError("Twiggy requires the PostgreSQL service in Docker Compose.")
    return url


url = database_url()
engine = create_engine(url, pool_pre_ping=True, pool_size=10, max_overflow=20)
metadata = MetaData()


def owned(**kwargs):
    return Column(
        "owner",
        String(64),
        ForeignKey("accounts.key", ondelete="CASCADE"),
        nullable=False,
        **kwargs,
    )


accounts = Table(
    "accounts",
    metadata,
    Column("key", String(64), primary_key=True),
    Column("profile", JSON, nullable=False),
    Column("version", Integer, nullable=False, server_default="0"),
    Column("event_seq", BigInteger, nullable=False, server_default="0"),
    # Kept out of the profile, which tools and suggestions read.
    Column("address", JSON(none_as_null=True)),
    # The person has checked their diet and allergies.
    Column("confirmed", Boolean, nullable=False, server_default="false"),
    # Test identities order without signing in. Nothing else may.
    Column("audit_head", JSON(none_as_null=True)),
    Column("sandbox", Boolean, nullable=False, server_default="false"),
)
# OAuth clients that registered themselves (RFC 7591), such as claude.ai connectors.
oauth_clients = Table(
    "oauth_clients",
    metadata,
    Column("id", String(64), primary_key=True),
    Column("name", String(80), nullable=False),
    Column("redirect_uris", JSON, nullable=False),
    Column("created", Double, nullable=False),
)
# One sign-in from request to refresh. Only digests of codes and refresh tokens are kept.
oauth_grants = Table(
    "oauth_grants",
    metadata,
    Column("id", String(64), primary_key=True),
    Column(
        "client_id",
        ForeignKey("oauth_clients.id", ondelete="CASCADE"),
        nullable=False,
    ),
    Column("owner", ForeignKey("accounts.key", ondelete="CASCADE")),
    Column("redirect_uri", String(500), nullable=False),
    Column("challenge", String(128), nullable=False),
    Column("scope", String(8), nullable=False),
    Column("state", String(500)),
    Column("code_hash", String(64), unique=True),
    Column("refresh_hash", String(64), unique=True),
    Column("access_key", String(64), index=True),
    Column("expires", Double, nullable=False),
)
security_log = Table(
    "security_log",
    metadata,
    owned(primary_key=True),
    Column("seq", BigInteger, primary_key=True),
    Column("entry", JSON, nullable=False),
    Column("checksum", String(64), nullable=False),
)
members = Table(
    "members",
    metadata,
    Column("email", String(254), primary_key=True),
    Column("password", String(256), nullable=False),
    Column("owner", ForeignKey(accounts.c.key), unique=True, nullable=False),
)
sessions = Table(
    "sessions",
    metadata,
    Column("key", String(64), primary_key=True),
    owned(index=True),
    Column("expires", BigInteger, nullable=False),
    Column("guard", JSON, nullable=False, server_default="{}"),
)
# One row per kitchen in the bag. The composite key keeps every line in its restaurant.
carts = Table(
    "carts",
    metadata,
    owned(primary_key=True),
    Column("restaurant_id", String(16), primary_key=True),
    UniqueConstraint("owner", "restaurant_id", name="uq_carts_owner_restaurant"),
)
cart_items = Table(
    "cart_items",
    metadata,
    Column("owner", String(64), primary_key=True),
    Column("dish_id", String(16), primary_key=True),
    Column("restaurant_id", String(16), nullable=False),
    Column("quantity", Integer, nullable=False),
    Column("position", Integer, nullable=False),
    ForeignKeyConstraint(
        ["owner", "restaurant_id"],
        ["carts.owner", "carts.restaurant_id"],
        name="fk_cart_items_cart",
        ondelete="CASCADE",
    ),
    CheckConstraint("quantity BETWEEN 1 AND 20", name="ck_cart_items_quantity"),
)
previews = Table(
    "previews",
    metadata,
    Column("confirmation_id", String(64), primary_key=True),
    owned(),
    Column("cart_version", Integer, nullable=False),
    Column("total", Integer, nullable=False),
    Column("expires_at", Double, nullable=False),
    Column("first_yes", String(80)),
    Column("approval", JSON(none_as_null=True)),
    Column("active", Boolean, nullable=False),
    Column("snapshot", JSON, nullable=False),
    CheckConstraint("total > 0", name="ck_previews_total"),
)
Index(
    "uq_previews_active_owner",
    previews.c.owner,
    unique=True,
    postgresql_where=previews.c.active,
)
orders = Table(
    "orders",
    metadata,
    Column("id", String(40), primary_key=True),
    owned(index=True),
    Column("confirmation_id", String(64), nullable=False),
    Column("total", Integer, nullable=False),
    Column("placed_at", Double, nullable=False),
    Column("cancelled", Boolean, nullable=False, server_default="false"),
    Column("reason", String(500)),
    Column("snapshot", JSON, nullable=False),
    UniqueConstraint("confirmation_id", name="uq_orders_confirmation"),
    CheckConstraint("total > 0", name="ck_orders_total"),
)
order_events = Table(
    "order_events",
    metadata,
    Column("order_id", ForeignKey("orders.id", ondelete="CASCADE"), primary_key=True),
    Column("status", String(24), primary_key=True),
    Column("at", Double, nullable=False),
    Column("announced", Boolean, nullable=False, server_default="false"),
)
Index(
    "ix_order_events_due",
    order_events.c.at,
    postgresql_where=~order_events.c.announced,
)
turns = Table(
    "turns",
    metadata,
    owned(primary_key=True),
    Column("turn_id", String(80), primary_key=True),
    Column("started", Double, nullable=False),
    Column("response", JSON(none_as_null=True)),
    Column("fingerprint", String(64)),
    Column("conversation", String(64)),
    Column("checkpoint", JSON(none_as_null=True)),
    Index("ix_turn_conversation", "owner", "conversation", "started"),
)
events = Table(
    "events",
    metadata,
    owned(primary_key=True),
    Column("seq", BigInteger, primary_key=True),
    Column("kind", String(24), nullable=False),
    Column("payload", JSON, nullable=False),
    Column("at", Double, nullable=False),
)
groups = Table(
    "groups",
    metadata,
    Column("id", String(40), primary_key=True),
    Column("code", String(64), unique=True, nullable=False),
    Column("host", ForeignKey("accounts.key", ondelete="CASCADE"), nullable=False),
    Column("city", String(40), nullable=False),
    Column("restaurant_id", String(16)),
    Column("status", String(12), nullable=False),
    Column("version", Integer, nullable=False, server_default="0"),
    Column("expires_at", Double, nullable=False),
    Column("quote", JSON(none_as_null=True)),
    Column("order_id", ForeignKey("orders.id", ondelete="SET NULL")),
    CheckConstraint("status IN ('open', 'locked', 'ordered')", name="ck_groups_status"),
)
group_members = Table(
    "group_members",
    metadata,
    Column("group_id", ForeignKey("groups.id", ondelete="CASCADE"), primary_key=True),
    owned(primary_key=True, index=True),
    Column("name", String(40), nullable=False),
    Column("joined", Double, nullable=False),
)
group_items = Table(
    "group_items",
    metadata,
    Column("group_id", String(40), primary_key=True),
    Column("owner", String(64), primary_key=True),
    Column("dish_id", String(16), primary_key=True),
    Column("quantity", Integer, nullable=False),
    ForeignKeyConstraint(
        ["group_id", "owner"],
        ["group_members.group_id", "group_members.owner"],
        name="fk_group_items_member",
        ondelete="CASCADE",
    ),
    CheckConstraint("quantity BETWEEN 1 AND 20", name="ck_group_items_quantity"),
)


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def issue(conn, owner, *, kind="browser", **options):
    token = "twg_" + secrets.token_urlsafe(32)
    conn.execute(
        insert(sessions).values(
            key=digest(token),
            owner=owner,
            guard={"kind": kind, **options},
            expires=int(time.time()) + 86400 * (1 if kind == "eval" else 7),
        )
    )
    return token


def create(profile, member=None, sandbox=False):
    owner = secrets.token_hex(32)
    with engine.begin() as conn:
        conn.execute(
            insert(accounts).values(key=owner, profile=profile, sandbox=sandbox)
        )
        if member:
            conn.execute(insert(members).values(owner=owner, **member))
        return issue(conn, owner, kind="eval" if sandbox else "browser")


def authenticate(conn, token):
    owner = conn.scalar(
        select(sessions.c.owner).where(
            sessions.c.key == digest(token), sessions.c.expires > time.time()
        )
    )
    if owner is None:
        raise HTTPException(401, "Invalid token")
    return owner


def owner_of(token):
    with engine.connect() as conn:
        return authenticate(conn, token)


def email_of(token):
    """The signed-in member's own email, or None for a guest."""
    with engine.connect() as conn:
        owner = authenticate(conn, token)
        return conn.scalar(select(members.c.email).where(members.c.owner == owner))


def load(conn, owner, lock):
    query = select(accounts).where(accounts.c.key == owner)
    account = conn.execute(query.with_for_update() if lock else query).first()
    if account is None:
        raise HTTPException(401, "Invalid token")
    lines = conn.execute(
        select(cart_items)
        .where(cart_items.c.owner == owner)
        .order_by(cart_items.c.position)
    )
    quote = conn.execute(
        select(previews).where(previews.c.owner == owner, previews.c.active)
    ).first()
    approval = quote.approval if quote else None
    if quote:
        first = {"first_yes": quote.first_yes} if quote.first_yes else {}
        quote = dict(quote.snapshot, expires_at=quote.expires_at, **first)
    placed = {}
    for o in conn.execute(
        select(orders)
        .where(orders.c.owner == owner)
        .order_by(orders.c.placed_at, orders.c.id)
    ):
        placed[o.id] = dict(o.snapshot, timeline={})
        if o.cancelled:
            placed[o.id].update(cancelled=True, reason=o.reason or "")
    for e in conn.execute(
        select(order_events)
        .join(orders)
        .where(orders.c.owner == owner)
        .order_by(order_events.c.at)
    ):
        placed[e.order_id]["timeline"][e.status] = e.at
    return dict(
        profile=account.profile,
        cart={line.dish_id: line.quantity for line in lines},
        version=account.version,
        orders=placed,
        quote=quote,
        approval=approval,
        seq=account.event_seq,
        address=account.address,
        confirmed=account.confirmed,
        sandbox=account.sandbox,
        member=conn.scalar(select(members.c.email).where(members.c.owner == owner))
        is not None,
    )


def emit(conn, owner, *changes):
    """Append durable events. The account lock allocates gapless per-user sequences."""
    if not changes:
        return
    last = conn.scalar(
        update(accounts)
        .where(accounts.c.key == owner)
        .values(event_seq=accounts.c.event_seq + len(changes))
        .returning(accounts.c.event_seq)
    )
    first = last - len(changes) + 1
    conn.execute(
        insert(events),
        [
            dict(owner=owner, seq=first + i, kind=kind, payload=payload, at=time.time())
            for i, (kind, payload) in enumerate(changes)
        ],
    )
    # Delivered only if this transaction commits. The key grants no access.
    conn.execute(select(func.pg_notify(CHANNEL, owner)))


def insert_order(conn, owner, order):
    timeline = order["timeline"]
    conn.execute(
        insert(orders).values(
            id=order["order_id"],
            owner=owner,
            confirmation_id=order["confirmation_id"],
            total=order["total"],
            placed_at=timeline["PLACED"],
            snapshot={k: v for k, v in order.items() if k != "timeline"},
        )
    )
    conn.execute(
        insert(order_events),
        [
            dict(order_id=order["order_id"], status=k, at=v, announced=k == "PLACED")
            for k, v in timeline.items()
        ],
    )


def save(conn, owner, old, new):
    changes = []
    fields = "profile", "version", "address", "confirmed"
    if any(old[k] != new[k] for k in fields):
        conn.execute(
            update(accounts)
            .where(accounts.c.key == owner)
            .values({k: new[k] for k in fields})
        )
    if list(old["cart"].items()) != list(new["cart"].items()):
        conn.execute(delete(carts).where(carts.c.owner == owner))
        if new["cart"]:
            from ..catalog import dishes

            venues = dict.fromkeys(dishes[k]["restaurant_id"] for k in new["cart"])
            conn.execute(
                insert(carts), [dict(owner=owner, restaurant_id=v) for v in venues]
            )
            conn.execute(
                insert(cart_items),
                [
                    dict(
                        owner=owner,
                        dish_id=k,
                        restaurant_id=dishes[k]["restaurant_id"],
                        quantity=q,
                        position=i,
                    )
                    for i, (k, q) in enumerate(new["cart"].items())
                ],
            )
    if old["version"] != new["version"]:
        changes.append(("cart-updated", {"version": new["version"]}))
    elif old["profile"] != new["profile"]:
        changes.append(("profile-updated", {}))
    before, after = old["quote"], new["quote"]
    if before != after or old["approval"] != new["approval"]:
        if before and (
            not after or before["confirmation_id"] != after["confirmation_id"]
        ):
            conn.execute(
                update(previews)
                .where(previews.c.confirmation_id == before["confirmation_id"])
                .values(active=False)
            )
            before = None
        if after and before:
            conn.execute(
                update(previews)
                .where(previews.c.confirmation_id == after["confirmation_id"])
                .values(
                    expires_at=after["expires_at"],
                    first_yes=after.get("first_yes"),
                    approval=new["approval"],
                )
            )
        elif after:
            conn.execute(
                insert(previews).values(
                    confirmation_id=after["confirmation_id"],
                    owner=owner,
                    cart_version=after["version"],
                    total=after["total"],
                    expires_at=after["expires_at"],
                    active=True,
                    snapshot=after,
                )
            )
        changes.append(("confirm-required" if after else "quote-closed", {}))
    for oid, order in new["orders"].items():
        if oid not in old["orders"]:
            insert_order(conn, owner, order)
            changes.append(("order-status", {"order_id": oid, "status": "PLACED"}))
        elif order.get("cancelled") and not old["orders"][oid].get("cancelled"):
            conn.execute(
                update(orders)
                .where(orders.c.id == oid)
                .values(cancelled=True, reason=order.get("reason", "")[:500])
            )
            changes.append(("order-status", {"order_id": oid, "status": "CANCELLED"}))
    emit(conn, owner, *changes)


def transact(token, fn, write=True, *, lease=None, effect=None, arguments=None):
    if not write:
        # One snapshot across the queries, so a read never mixes two versions.
        with engine.connect().execution_options(
            isolation_level="REPEATABLE READ"
        ) as conn:
            return fn(load(conn, authenticate(conn, token), False))
    with engine.begin() as conn:
        owner = authenticate(conn, token)
        state = load(conn, owner, True)
        session_filter = sessions.c.key == digest(token)
        guard = conn.scalar(
            select(sessions.c.guard).where(session_filter).with_for_update()
        )
        if guard is None:
            raise HTTPException(401, "Session ended")
        state.update(guard=guard, session_key=digest(token))
        before = copy.deepcopy(state)
        result = fn(state)
        if lease:
            key = lease_key(owner, lease)
            if not conn.scalar(select(turns.c.turn_id).where(key).with_for_update()):
                raise HTTPException(409, "Turn superseded.")
            if effect:
                conn.execute(
                    update(turns)
                    .where(key)
                    .values(checkpoint=dict(effect=effect, result=result))
                )
        if before["guard"].get("paused_until") != guard.get("paused_until"):
            emit(conn, owner, ("assistant-paused", {}))
        if before["guard"] != guard:
            conn.execute(update(sessions).where(session_filter).values(guard=guard))
        save(conn, owner, before, state)
        if effect or (lease and before != state):
            from ..audit import record

            record(conn, owner, token, effect or "chat_update", arguments, result)
        return result


def conversation_key(token, conversation):
    return digest(token + "|" + conversation)


def history(token, conversation, reply_to=None):
    with engine.connect() as conn:
        owner = authenticate(conn, token)
        query = select(turns.c.response).where(
            turns.c.owner == owner,
            turns.c.conversation == conversation_key(token, conversation),
            turns.c.response.is_not(None),
        )
        if reply_to:
            query = query.where(turns.c.turn_id == reply_to)
        return list(
            conn.scalars(
                query.order_by(turns.c.started.desc()).limit(1 if reply_to else 20)
            )
        )[::-1]


def reserve_turn(token, turn):
    now = time.time()
    fingerprint = digest(turn.model_dump_json())
    conversation = conversation_key(token, turn.conversation_id)
    with engine.begin() as conn:
        owner = authenticate(conn, token)
        key = (turns.c.owner == owner) & (turns.c.turn_id == turn.turn_id)
        claimed = conn.execute(
            text(
                "INSERT INTO turns (owner,turn_id,started,fingerprint,conversation) VALUES (:o,:t,:now,:f,:c) ON CONFLICT DO NOTHING"
            ),
            dict(o=owner, t=turn.turn_id, now=now, f=fingerprint, c=conversation),
        ).rowcount
        if claimed:
            return now, None, None
        row = conn.execute(select(turns).where(key).with_for_update()).one()
        if row.fingerprint != fingerprint or row.conversation != conversation:
            raise HTTPException(409, "Turn ID already used with a different request.")
        if row.response is not None:
            return now, row.response, None
        if row.started > now - 120:
            raise HTTPException(409, "Turn in progress. Retry the same message.")
        conn.execute(update(turns).where(key).values(started=now))
        return now, None, row.checkpoint


def lease_key(owner, lease):
    turn_id, started = lease
    return (
        (turns.c.owner == owner)
        & (turns.c.turn_id == turn_id)
        & (turns.c.started == started)
        & turns.c.response.is_(None)
    )


def finish_turn(token, lease, response):
    with engine.begin() as conn:
        owner = authenticate(conn, token)
        values = (
            dict(response=response, checkpoint=None)
            if response is not None
            else dict(started=time.time() - 121)
        )
        if not conn.execute(
            update(turns).where(lease_key(owner, lease)).values(**values)
        ).rowcount:
            raise HTTPException(409, "Turn superseded.")
