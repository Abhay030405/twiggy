"""Save a delivery address and record what an account confirmed before ordering."""

import sqlalchemy as sa
from alembic import op

revision = "005"
down_revision = "004"


def upgrade():
    op.add_column("accounts", sa.Column("address", sa.JSON()))
    for name in ("confirmed", "sandbox"):
        op.add_column(
            "accounts",
            sa.Column(name, sa.Boolean(), nullable=False, server_default="false"),
        )


def downgrade():
    for name in ("sandbox", "confirmed", "address"):
        op.drop_column("accounts", name)
