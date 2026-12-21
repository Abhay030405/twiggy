import sqlalchemy as sa
from alembic import op

revision = "001"
down_revision = None


def upgrade():
    op.create_table(
        "accounts",
        sa.Column("key", sa.String(64), primary_key=True),
        sa.Column("state", sa.JSON, nullable=False),
    )
    op.create_table(
        "members",
        sa.Column("email", sa.String(254), primary_key=True),
        sa.Column("password", sa.String(256), nullable=False),
        sa.Column(
            "owner",
            sa.String(64),
            sa.ForeignKey("accounts.key"),
            unique=True,
            nullable=False,
        ),
    )
    op.create_table(
        "sessions",
        sa.Column("key", sa.String(64), primary_key=True),
        sa.Column(
            "owner", sa.String(64), sa.ForeignKey("accounts.key"), nullable=False
        ),
        sa.Column("expires", sa.BigInteger, nullable=False),
    )


def downgrade():
    for name in ("sessions", "members", "accounts"):
        op.drop_table(name)
