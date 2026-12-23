"""Link security decisions to an account-owned chain head."""

import sqlalchemy as sa
from alembic import op

revision = "007"
down_revision = "006"


def upgrade():
    op.add_column("accounts", sa.Column("audit_head", sa.JSON()))
    op.create_table(
        "security_log",
        sa.Column(
            "owner",
            sa.String(64),
            sa.ForeignKey("accounts.key", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("seq", sa.BigInteger(), primary_key=True),
        sa.Column("entry", sa.JSON(), nullable=False),
        sa.Column("checksum", sa.String(64), nullable=False),
    )
    op.execute("""DO $$ BEGIN IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname='twiggy_runtime') THEN
        REVOKE UPDATE, DELETE ON security_log FROM twiggy_runtime;
    END IF; END $$""")


def downgrade():
    op.drop_table("security_log")
    op.drop_column("accounts", "audit_head")
