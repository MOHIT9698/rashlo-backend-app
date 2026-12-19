from datetime import datetime
from enum import Enum

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from auth.models import utcnow
from database import Base


class OrderStatus(str, Enum):
    PLACED = "placed"  # sent by the customer, waiting for the shop
    ACCEPTED = "accepted"  # the shop priced it and will deliver
    OUT_FOR_DELIVERY = "out_for_delivery"  # delivery orders
    READY_FOR_PICKUP = "ready_for_pickup"  # pickup orders: packed and waiting at the shop
    DELIVERED = "delivered"  # handed over: delivered, or collected for pickup
    CANCELLED = "cancelled"


# Orders still moving: a customer with one of these can't delete their account.
ACTIVE_STATUSES = (
    OrderStatus.PLACED.value,
    OrderStatus.ACCEPTED.value,
    OrderStatus.OUT_FOR_DELIVERY.value,
    OrderStatus.READY_FOR_PICKUP.value,
)


class PaymentMethod(str, Enum):
    CASH_ON_DELIVERY = "cash_on_delivery"  # cash to the rider, or at the counter for pickup
    ONLINE = "online"  # recorded only for now: no payment gateway yet


class FulfillmentType(str, Enum):
    DELIVERY = "delivery"  # the shop brings it to a saved address
    PICKUP = "pickup"  # the customer collects it from the shop


class DeliverySlot(str, Enum):
    """When a delivery order should arrive. Pickup orders have none."""

    ASAP = "asap"
    AFTERNOON = "afternoon"
    EVENING = "evening"


class Order(Base):
    """An order a customer placed with their trusted shop.

    The customer sends what they want (no prices) and whether it's delivered (with a time slot) or
    picked up; the shop prices every line and sets the delivery fee when it accepts. The shop name
    and delivery address are copied in, so the order reads the same after either changes. When a
    customer deletes their account, ``customer_id`` and the delivery details are cleared: the shop
    keeps the order, without anything that names the person.
    """

    __tablename__ = "orders"
    __table_args__ = (
        Index("ix_orders_customer_created", "customer_id", "created_at"),
        Index("ix_orders_shop_created", "shop_id", "created_at"),
        CheckConstraint(
            "status IN ('placed', 'accepted', 'out_for_delivery', 'ready_for_pickup', 'delivered',"
            " 'cancelled')",
            name="ck_orders_status",
        ),
        CheckConstraint("payment_method IN ('cash_on_delivery', 'online')", name="ck_orders_payment_method"),
        CheckConstraint("fulfillment_type IN ('delivery', 'pickup')", name="ck_orders_fulfillment_type"),
        # A delivery order has a slot; a pickup order has none.
        CheckConstraint(
            # IS NOT NULL: a NULL slot would make IN unknown, and CHECK lets unknown through.
            "(fulfillment_type = 'delivery' AND delivery_slot IS NOT NULL"
            " AND delivery_slot IN ('asap', 'afternoon', 'evening'))"
            " OR (fulfillment_type = 'pickup' AND delivery_slot IS NULL)",
            name="ck_orders_delivery_slot",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    customer_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    shop_id: Mapped[int | None] = mapped_column(ForeignKey("shops.id", ondelete="SET NULL"))
    shop_name: Mapped[str] = mapped_column(String(100))
    status: Mapped[str] = mapped_column(String(20), default=OrderStatus.PLACED.value)
    payment_method: Mapped[str] = mapped_column(String(30), default=PaymentMethod.CASH_ON_DELIVERY.value)
    fulfillment_type: Mapped[str] = mapped_column(String(10), default=FulfillmentType.DELIVERY.value)
    delivery_slot: Mapped[str | None] = mapped_column(String(10))
    # The delivery_* fields are null for pickup orders.
    delivery_address_type: Mapped[str | None] = mapped_column(String(10))
    delivery_address: Mapped[str | None] = mapped_column(String(500))
    delivery_latitude: Mapped[float | None] = mapped_column(Float)
    delivery_longitude: Mapped[float | None] = mapped_column(Float)
    note: Mapped[str | None] = mapped_column(String(500))
    # Null until the shop accepts the order.
    items_total: Mapped[float | None] = mapped_column(Numeric(10, 2))
    delivery_fee: Mapped[float | None] = mapped_column(Numeric(10, 2))
    amount: Mapped[float | None] = mapped_column(Numeric(10, 2))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    items: Mapped[list["OrderItem"]] = relationship(
        back_populates="order", cascade="all, delete-orphan", order_by="OrderItem.id", lazy="selectin"
    )

    @property
    def order_number(self) -> str:
        return f"ORD-{10000 + self.id}"


class OrderItem(Base):
    """One cart line of an order: an item, brand and pack size, and how many packs."""

    __tablename__ = "order_items"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id", ondelete="CASCADE"), index=True)
    # The catalog item id; null for an item the customer typed in.
    item_id: Mapped[str | None] = mapped_column(String(64))
    item_name: Mapped[str] = mapped_column(String(100))
    category_id: Mapped[str] = mapped_column(String(50))
    brand: Mapped[str | None] = mapped_column(String(50))
    # Pack size as the app shows it, e.g. "1kg", "500ml".
    quantity: Mapped[str] = mapped_column(String(30))
    # Number of packs.
    count: Mapped[int] = mapped_column(Integer)
    is_custom: Mapped[bool] = mapped_column(Boolean, default=False)
    # Price of one pack, set by the shop on accept.
    price: Mapped[float | None] = mapped_column(Numeric(10, 2))

    order: Mapped[Order] = relationship(back_populates="items")
