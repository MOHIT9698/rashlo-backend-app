"""orders: delivery or pickup, delivery time slot, online payment, ready_for_pickup status

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-11
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_STATUS_OLD = "status IN ('placed', 'accepted', 'out_for_delivery', 'delivered', 'cancelled')"
_STATUS_NEW = "status IN ('placed', 'accepted', 'out_for_delivery', 'ready_for_pickup', 'delivered', 'cancelled')"
_SLOT = (
    "(fulfillment_type = 'delivery' AND delivery_slot IS NOT NULL"
    " AND delivery_slot IN ('asap', 'afternoon', 'evening'))"
    " OR (fulfillment_type = 'pickup' AND delivery_slot IS NULL)"
)


def upgrade() -> None:
    with op.batch_alter_table("orders") as batch:
        batch.add_column(sa.Column("fulfillment_type", sa.String(10), nullable=False, server_default="delivery"))
        batch.add_column(sa.Column("delivery_slot", sa.String(10), nullable=True))
    # Every order so far was a delivery; give them the default slot.
    op.execute("UPDATE orders SET delivery_slot = 'asap'")
    with op.batch_alter_table("orders") as batch:
        batch.alter_column("fulfillment_type", existing_type=sa.String(10), server_default=None)
        batch.drop_constraint("ck_orders_status", type_="check")
        batch.create_check_constraint("ck_orders_status", _STATUS_NEW)
        batch.drop_constraint("ck_orders_payment_method", type_="check")
        batch.create_check_constraint("ck_orders_payment_method", "payment_method IN ('cash_on_delivery', 'online')")
        batch.create_check_constraint("ck_orders_fulfillment_type", "fulfillment_type IN ('delivery', 'pickup')")
        batch.create_check_constraint("ck_orders_delivery_slot", _SLOT)


def downgrade() -> None:
    # The old schema knows only cash delivery orders: map what it can't hold onto what it can.
    op.execute("UPDATE orders SET status = 'accepted' WHERE status = 'ready_for_pickup'")
    op.execute("UPDATE orders SET payment_method = 'cash_on_delivery' WHERE payment_method = 'online'")
    with op.batch_alter_table("orders") as batch:
        batch.drop_constraint("ck_orders_delivery_slot", type_="check")
        batch.drop_constraint("ck_orders_fulfillment_type", type_="check")
        batch.drop_constraint("ck_orders_payment_method", type_="check")
        batch.create_check_constraint("ck_orders_payment_method", "payment_method IN ('cash_on_delivery')")
        batch.drop_constraint("ck_orders_status", type_="check")
        batch.create_check_constraint("ck_orders_status", _STATUS_OLD)
        batch.drop_column("delivery_slot")
        batch.drop_column("fulfillment_type")
