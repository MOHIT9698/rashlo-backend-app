from datetime import datetime
from enum import Enum

from sqlalchemy import Boolean, CheckConstraint, DateTime, Float, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from auth.models import utcnow
from database import Base


class AddressType(str, Enum):
    HOME = "home"
    WORK = "work"
    OTHER = "other"


class Address(Base):
    """A customer's saved delivery address: at most MAX_CUSTOMER_ADDRESSES each, exactly one default."""

    __tablename__ = "customer_addresses"
    __table_args__ = (
        CheckConstraint("address_type IN ('home', 'work', 'other')", name="ck_customer_addresses_type"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    customer_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    address_type: Mapped[str] = mapped_column(String(10))
    full_address: Mapped[str] = mapped_column(String(500))
    latitude: Mapped[float | None] = mapped_column(Float)
    longitude: Mapped[float | None] = mapped_column(Float)
    is_default: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class TrustedShop(Base):
    """The one shop a customer orders from. No row: the customer must choose one before ordering."""

    __tablename__ = "customer_trusted_shops"

    customer_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    shop_id: Mapped[int] = mapped_column(ForeignKey("shops.id", ondelete="CASCADE"), index=True)
    selected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)
