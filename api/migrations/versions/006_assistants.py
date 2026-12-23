"""Separate browser sessions from assistants and persist approval decisions."""

import sqlalchemy as sa
from alembic import op

revision = "006"
down_revision = "005"


def upgrade():
    op.add_column(
        "sessions", sa.Column("guard", sa.JSON(), nullable=False, server_default="{}")
    )
    op.add_column("previews", sa.Column("approval", sa.JSON()))


def downgrade():
    op.drop_column("previews", "approval")
    op.drop_column("sessions", "guard")
