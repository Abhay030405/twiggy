"""OAuth sign-in for remote MCP clients."""

import sqlalchemy as sa
from alembic import op

revision = "008"
down_revision = "007"


def upgrade():
    op.create_table(
        "oauth_clients",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("name", sa.String(80), nullable=False),
        sa.Column("redirect_uris", sa.JSON(), nullable=False),
        sa.Column("created", sa.Double(), nullable=False),
    )
    op.create_table(
        "oauth_grants",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column(
            "client_id",
            sa.String(64),
            sa.ForeignKey("oauth_clients.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "owner", sa.String(64), sa.ForeignKey("accounts.key", ondelete="CASCADE")
        ),
        sa.Column("redirect_uri", sa.String(500), nullable=False),
        sa.Column("challenge", sa.String(128), nullable=False),
        sa.Column("scope", sa.String(8), nullable=False),
        sa.Column("state", sa.String(500)),
        sa.Column("code_hash", sa.String(64), unique=True),
        sa.Column("refresh_hash", sa.String(64), unique=True),
        sa.Column("access_key", sa.String(64), index=True),
        sa.Column("expires", sa.Double(), nullable=False),
    )


def downgrade():
    op.drop_table("oauth_grants")
    op.drop_table("oauth_clients")
