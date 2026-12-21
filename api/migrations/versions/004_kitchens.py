"""Let one bag hold dishes from several kitchens. Each line stays with its own."""

from alembic import op

revision = "004"
down_revision = "003"


def upgrade():
    op.drop_constraint("carts_pkey", "carts", type_="primary")
    op.create_primary_key("carts_pkey", "carts", ["owner", "restaurant_id"])


def downgrade():
    # The old schema holds one kitchen per bag, so only one can stay.
    op.execute(
        "DELETE FROM carts a USING carts b "
        "WHERE a.owner = b.owner AND a.restaurant_id > b.restaurant_id"
    )
    op.drop_constraint("carts_pkey", "carts", type_="primary")
    op.create_primary_key("carts_pkey", "carts", ["owner"])
