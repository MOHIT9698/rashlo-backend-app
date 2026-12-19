"""orders with items, prices and delivery details; customer-added local shops

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-10
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # ---- shops: customer-added (no owner, unverified) + delivery details ----
    with op.batch_alter_table("shops") as batch:
        batch.alter_column("owner_id", existing_type=sa.Integer(), nullable=True)
        batch.alter_column("phone_number", existing_type=sa.String(16), nullable=True)
        batch.add_column(sa.Column("added_by_id", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("verified", sa.Boolean(), nullable=False, server_default=sa.false()))
        batch.add_column(sa.Column("delivery_radius_km", sa.Float(), nullable=False, server_default="5"))
        batch.add_column(sa.Column("open_now", sa.Boolean(), nullable=False, server_default=sa.true()))
        batch.add_column(sa.Column("categories_served", sa.JSON(), nullable=False, server_default="[]"))
        batch.create_foreign_key("fk_shops_added_by_id_users", "users", ["added_by_id"], ["id"], ondelete="SET NULL")
        batch.create_index("ix_shops_added_by_id", ["added_by_id"])
    # Every shop so far belongs to a store account.
    op.execute("UPDATE shops SET verified = true WHERE owner_id IS NOT NULL")

    # ---- orders: what was ordered, where it goes, what it costs ----
    with op.batch_alter_table("orders") as batch:
        batch.add_column(sa.Column("shop_name", sa.String(100), nullable=False, server_default=""))
        batch.add_column(
            sa.Column("payment_method", sa.String(30), nullable=False, server_default="cash_on_delivery")
        )
        batch.add_column(sa.Column("delivery_address_type", sa.String(10), nullable=True))
        batch.add_column(sa.Column("delivery_address", sa.String(500), nullable=True))
        batch.add_column(sa.Column("delivery_latitude", sa.Float(), nullable=True))
        batch.add_column(sa.Column("delivery_longitude", sa.Float(), nullable=True))
        batch.add_column(sa.Column("note", sa.String(500), nullable=True))
        batch.add_column(sa.Column("items_total", sa.Numeric(10, 2), nullable=True))
        batch.add_column(sa.Column("delivery_fee", sa.Numeric(10, 2), nullable=True))
        batch.add_column(sa.Column("amount", sa.Numeric(10, 2), nullable=True))
        batch.add_column(
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now())
        )
        batch.drop_index("ix_orders_shop_id")
        batch.create_index("ix_orders_shop_created", ["shop_id", "created_at"])
        batch.create_check_constraint(
            "ck_orders_status", "status IN ('placed', 'accepted', 'out_for_delivery', 'delivered', 'cancelled')"
        )
        batch.create_check_constraint("ck_orders_payment_method", "payment_method IN ('cash_on_delivery')")
    # Orders from before this migration get their shop's current name; then the app always sets it.
    op.execute("UPDATE orders SET shop_name = shops.name FROM shops WHERE shops.id = orders.shop_id")
    with op.batch_alter_table("orders") as batch:
        batch.alter_column("shop_name", existing_type=sa.String(100), server_default=None)

    op.create_table(
        "order_items",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("order_id", sa.Integer(), sa.ForeignKey("orders.id", ondelete="CASCADE"), nullable=False),
        sa.Column("item_id", sa.String(64), nullable=True),
        sa.Column("item_name", sa.String(100), nullable=False),
        sa.Column("category_id", sa.String(50), nullable=False),
        sa.Column("brand", sa.String(50), nullable=True),
        sa.Column("quantity", sa.String(30), nullable=False),
        sa.Column("count", sa.Integer(), nullable=False),
        sa.Column("is_custom", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("price", sa.Numeric(10, 2), nullable=True),
    )
    op.create_index("ix_order_items_order_id", "order_items", ["order_id"])


def downgrade() -> None:
    op.drop_index("ix_order_items_order_id", table_name="order_items")
    op.drop_table("order_items")

    with op.batch_alter_table("orders") as batch:
        batch.drop_constraint("ck_orders_payment_method", type_="check")
        batch.drop_constraint("ck_orders_status", type_="check")
        batch.drop_index("ix_orders_shop_created")
        batch.create_index("ix_orders_shop_id", ["shop_id"])
        for column in (
            "updated_at", "amount", "delivery_fee", "items_total", "note", "delivery_longitude",
            "delivery_latitude", "delivery_address", "delivery_address_type", "payment_method", "shop_name",
        ):
            batch.drop_column(column)

    # Customer-added shops have no owner and can't exist in the old schema.
    op.execute("DELETE FROM shops WHERE owner_id IS NULL")
    op.execute("UPDATE shops SET phone_number = '' WHERE phone_number IS NULL")
    with op.batch_alter_table("shops") as batch:
        batch.drop_index("ix_shops_added_by_id")
        batch.drop_constraint("fk_shops_added_by_id_users", type_="foreignkey")
        for column in ("categories_served", "open_now", "delivery_radius_km", "verified", "added_by_id"):
            batch.drop_column(column)
        batch.alter_column("phone_number", existing_type=sa.String(16), nullable=False)
        batch.alter_column("owner_id", existing_type=sa.Integer(), nullable=False)
