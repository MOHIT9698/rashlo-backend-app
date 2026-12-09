"""shops, customer addresses, trusted shops, orders; delete_account OTP purpose

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-02
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # "delete_account" is longer than the old varchar(10).
    with op.batch_alter_table("otp_requests") as batch:
        batch.drop_constraint("ck_otp_requests_purpose", type_="check")
        batch.alter_column("purpose", type_=sa.String(20), existing_type=sa.String(10), existing_nullable=False)
        batch.create_check_constraint(
            "ck_otp_requests_purpose", "purpose IN ('register', 'login', 'delete_account')"
        )

    op.create_table(
        "shops",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("owner_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("phone_number", sa.String(16), nullable=False),
        sa.Column("full_address", sa.String(500), nullable=False),
        sa.Column("latitude", sa.Float(), nullable=False),
        sa.Column("longitude", sa.Float(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("owner_id", name="uq_shops_owner_id"),
    )
    op.create_index("ix_shops_latitude_longitude", "shops", ["latitude", "longitude"])

    op.create_table(
        "customer_addresses",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("customer_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("address_type", sa.String(10), nullable=False),
        sa.Column("full_address", sa.String(500), nullable=False),
        sa.Column("latitude", sa.Float(), nullable=True),
        sa.Column("longitude", sa.Float(), nullable=True),
        sa.Column("is_default", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("address_type IN ('home', 'work', 'other')", name="ck_customer_addresses_type"),
    )
    op.create_index("ix_customer_addresses_customer_id", "customer_addresses", ["customer_id"])

    op.create_table(
        "customer_trusted_shops",
        sa.Column(
            "customer_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
        ),
        sa.Column("shop_id", sa.Integer(), sa.ForeignKey("shops.id", ondelete="CASCADE"), nullable=False),
        sa.Column("selected_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_customer_trusted_shops_shop_id", "customer_trusted_shops", ["shop_id"])

    op.create_table(
        "orders",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("customer_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("shop_id", sa.Integer(), sa.ForeignKey("shops.id", ondelete="SET NULL"), nullable=True),
        sa.Column("status", sa.String(20), nullable=False, server_default="placed"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_orders_customer_created", "orders", ["customer_id", "created_at"])
    op.create_index("ix_orders_shop_id", "orders", ["shop_id"])


def downgrade() -> None:
    op.drop_index("ix_orders_shop_id", table_name="orders")
    op.drop_index("ix_orders_customer_created", table_name="orders")
    op.drop_table("orders")
    op.drop_index("ix_customer_trusted_shops_shop_id", table_name="customer_trusted_shops")
    op.drop_table("customer_trusted_shops")
    op.drop_index("ix_customer_addresses_customer_id", table_name="customer_addresses")
    op.drop_table("customer_addresses")
    op.drop_index("ix_shops_latitude_longitude", table_name="shops")
    op.drop_table("shops")

    op.execute("DELETE FROM otp_requests WHERE purpose = 'delete_account'")
    with op.batch_alter_table("otp_requests") as batch:
        batch.drop_constraint("ck_otp_requests_purpose", type_="check")
        batch.alter_column("purpose", type_=sa.String(10), existing_type=sa.String(20), existing_nullable=False)
        batch.create_check_constraint("ck_otp_requests_purpose", "purpose IN ('register', 'login')")
