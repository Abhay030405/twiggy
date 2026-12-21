"""Bind retries, approval prompts and resumable effects to a session."""

import sqlalchemy as sa
from alembic import op

revision = "003"
down_revision = "002"


def upgrade():
    op.add_column("turns", sa.Column("fingerprint", sa.String(64)))
    op.add_column("turns", sa.Column("conversation", sa.String(64)))
    op.add_column("turns", sa.Column("checkpoint", sa.JSON()))
    op.create_index(
        "ix_turn_conversation", "turns", ["owner", "conversation", "started"]
    )


def downgrade():
    op.drop_index("ix_turn_conversation", table_name="turns")
    for name in ("checkpoint", "conversation", "fingerprint"):
        op.drop_column("turns", name)
