from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from auth.models import utcnow
from database import Base


class Order(Base):
    """An order a customer placed with a shop.

    Only what the customer profile needs for now (order count, last order); items, totals and
    the delivery address come with the ordering APIs. When a customer deletes their account,
    ``customer_id`` becomes NULL: the shop keeps its order history, with nothing that names the customer.
    """

    __tablename__ = "orders"
    __table_args__ = (Index("ix_orders_customer_created", "customer_id", "created_at"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    customer_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    shop_id: Mapped[int | None] = mapped_column(ForeignKey("shops.id", ondelete="SET NULL"), index=True)
    status: Mapped[str] = mapped_column(String(20), default="placed")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
