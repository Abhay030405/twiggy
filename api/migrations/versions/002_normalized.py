"""Move account JSON into carts, previews, orders, turns and events. Add groups."""

import time

import sqlalchemy as sa
from alembic import op

revision = "002"
down_revision = "001"


def owner(**kwargs):
    return sa.Column(
        "owner",
        sa.String(64),
        sa.ForeignKey("accounts.key", ondelete="CASCADE"),
        nullable=False,
        **kwargs,
    )


def upgrade():
    op.add_column("accounts", sa.Column("profile", sa.JSON))
    for name, kind in (("version", sa.Integer), ("event_seq", sa.BigInteger)):
        op.add_column(
            "accounts", sa.Column(name, kind, nullable=False, server_default="0")
        )
    op.drop_constraint("sessions_owner_fkey", "sessions", type_="foreignkey")
    op.create_foreign_key(
        "sessions_owner_fkey",
        "sessions",
        "accounts",
        ["owner"],
        ["key"],
        ondelete="CASCADE",
    )
    op.create_index("ix_sessions_owner", "sessions", ["owner"])
    op.create_table(
        "carts",
        owner(primary_key=True),
        sa.Column("restaurant_id", sa.String(16), nullable=False),
        sa.UniqueConstraint("owner", "restaurant_id", name="uq_carts_owner_restaurant"),
    )
    op.create_table(
        "cart_items",
        sa.Column("owner", sa.String(64), primary_key=True),
        sa.Column("dish_id", sa.String(16), primary_key=True),
        sa.Column("restaurant_id", sa.String(16), nullable=False),
        sa.Column("quantity", sa.Integer, nullable=False),
        sa.Column("position", sa.Integer, nullable=False),
        sa.ForeignKeyConstraint(
            ["owner", "restaurant_id"],
            ["carts.owner", "carts.restaurant_id"],
            name="fk_cart_items_cart",
            ondelete="CASCADE",
        ),
        sa.CheckConstraint("quantity BETWEEN 1 AND 20", name="ck_cart_items_quantity"),
    )
    previews = op.create_table(
        "previews",
        sa.Column("confirmation_id", sa.String(64), primary_key=True),
        owner(),
        sa.Column("cart_version", sa.Integer, nullable=False),
        sa.Column("total", sa.Integer, nullable=False),
        sa.Column("expires_at", sa.Double, nullable=False),
        sa.Column("first_yes", sa.String(80)),
        sa.Column("active", sa.Boolean, nullable=False),
        sa.Column("snapshot", sa.JSON, nullable=False),
        sa.CheckConstraint("total > 0", name="ck_previews_total"),
    )
    op.create_index(
        "uq_previews_active_owner",
        "previews",
        ["owner"],
        unique=True,
        postgresql_where=sa.text("active"),
    )
    orders = op.create_table(
        "orders",
        sa.Column("id", sa.String(40), primary_key=True),
        owner(),
        sa.Column("confirmation_id", sa.String(64), nullable=False),
        sa.Column("total", sa.Integer, nullable=False),
        sa.Column("placed_at", sa.Double, nullable=False),
        sa.Column("cancelled", sa.Boolean, nullable=False, server_default="false"),
        sa.Column("reason", sa.String(500)),
        sa.Column("snapshot", sa.JSON, nullable=False),
        sa.UniqueConstraint("confirmation_id", name="uq_orders_confirmation"),
        sa.CheckConstraint("total > 0", name="ck_orders_total"),
    )
    op.create_index("ix_orders_owner", "orders", ["owner"])
    order_events = op.create_table(
        "order_events",
        sa.Column(
            "order_id",
            sa.String(40),
            sa.ForeignKey("orders.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("status", sa.String(24), primary_key=True),
        sa.Column("at", sa.Double, nullable=False),
        sa.Column("announced", sa.Boolean, nullable=False, server_default="false"),
    )
    op.create_index(
        "ix_order_events_due",
        "order_events",
        ["at"],
        postgresql_where=sa.text("NOT announced"),
    )
    op.create_table(
        "turns",
        owner(primary_key=True),
        sa.Column("turn_id", sa.String(80), primary_key=True),
        sa.Column("started", sa.Double, nullable=False),
        sa.Column("response", sa.JSON),
    )
    op.create_table(
        "events",
        owner(primary_key=True),
        sa.Column("seq", sa.BigInteger, primary_key=True),
        sa.Column("kind", sa.String(24), nullable=False),
        sa.Column("payload", sa.JSON, nullable=False),
        sa.Column("at", sa.Double, nullable=False),
    )
    op.create_table(
        "groups",
        sa.Column("id", sa.String(40), primary_key=True),
        sa.Column("code", sa.String(64), unique=True, nullable=False),
        sa.Column(
            "host",
            sa.String(64),
            sa.ForeignKey("accounts.key", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("city", sa.String(40), nullable=False),
        sa.Column("restaurant_id", sa.String(16)),
        sa.Column("status", sa.String(12), nullable=False),
        sa.Column("version", sa.Integer, nullable=False, server_default="0"),
        sa.Column("expires_at", sa.Double, nullable=False),
        sa.Column("quote", sa.JSON),
        sa.Column(
            "order_id",
            sa.String(40),
            sa.ForeignKey("orders.id", ondelete="SET NULL"),
        ),
        sa.CheckConstraint(
            "status IN ('open', 'locked', 'ordered')", name="ck_groups_status"
        ),
    )
    op.create_table(
        "group_members",
        sa.Column(
            "group_id",
            sa.String(40),
            sa.ForeignKey("groups.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        owner(primary_key=True),
        sa.Column("name", sa.String(40), nullable=False),
        sa.Column("joined", sa.Double, nullable=False),
    )
    op.create_index("ix_group_members_owner", "group_members", ["owner"])
    op.create_table(
        "group_items",
        sa.Column("group_id", sa.String(40), primary_key=True),
        sa.Column("owner", sa.String(64), primary_key=True),
        sa.Column("dish_id", sa.String(16), primary_key=True),
        sa.Column("quantity", sa.Integer, nullable=False),
        sa.ForeignKeyConstraint(
            ["group_id", "owner"],
            ["group_members.group_id", "group_members.owner"],
            name="fk_group_items_member",
            ondelete="CASCADE",
        ),
        sa.CheckConstraint("quantity BETWEEN 1 AND 20", name="ck_group_items_quantity"),
    )
    copy_state(op.get_bind(), previews, orders, order_events)
    op.alter_column("accounts", "profile", nullable=False)
    op.drop_column("accounts", "state")


def copy_state(conn, previews, orders, order_events):
    """Keep profiles, versions, live quotes and orders.

    Open carts are rebuilt from the live quote only: v1 rows held dish IDs without a
    restaurant, and migrations deliberately cannot read the private catalog.
    """
    now = time.time()
    rows = conn.execute(sa.text("SELECT key, state FROM accounts")).all()
    for key, state in rows:
        quote = state.get("quote")
        lines = quote["lines"] if quote else []
        dropped = bool(state["cart"]) and not lines
        conn.execute(
            sa.text(
                "UPDATE accounts SET profile = CAST(:p AS json), version = :v "
                "WHERE key = :k"
            ).bindparams(sa.bindparam("p", type_=sa.JSON)),
            dict(p=state["profile"], v=state["version"] + dropped, k=key),
        )
        if lines:
            venue = lines[0]["restaurant_id"]
            conn.execute(
                sa.text("INSERT INTO carts VALUES (:o, :r)"), dict(o=key, r=venue)
            )
            for i, line in enumerate(lines):
                conn.execute(
                    sa.text(
                        "INSERT INTO cart_items "
                        "(owner, dish_id, restaurant_id, quantity, position) "
                        "VALUES (:o, :d, :r, :q, :i)"
                    ),
                    dict(o=key, d=line["id"], r=venue, q=line["quantity"], i=i),
                )
            conn.execute(
                previews.insert().values(
                    confirmation_id=quote["confirmation_id"],
                    owner=key,
                    cart_version=quote["version"],
                    total=quote["total"],
                    expires_at=quote["expires_at"],
                    first_yes=quote.get("first_yes"),
                    active=True,
                    snapshot=quote,
                )
            )
        for oid, order in state["orders"].items():
            timeline = order.pop("timeline")
            conn.execute(
                orders.insert().values(
                    id=oid,
                    owner=key,
                    confirmation_id=order["confirmation_id"],
                    total=order["total"],
                    placed_at=timeline["PLACED"],
                    cancelled=bool(order.pop("cancelled", False)),
                    reason=order.pop("reason", None),
                    snapshot=order,
                )
            )
            for status, at in timeline.items():
                conn.execute(
                    order_events.insert().values(
                        order_id=oid, status=status, at=at, announced=at <= now
                    )
                )


def downgrade():
    raise RuntimeError("Restore a backup instead of downgrading past 002")
