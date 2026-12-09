from datetime import datetime

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Index, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from auth.models import utcnow
from database import Base


class Shop(Base):
    """A store account's shop. Customers find shops near them and pick one as their trusted shop."""

    __tablename__ = "shops"
    __table_args__ = (
        # One shop per store account.
        UniqueConstraint("owner_id", name="uq_shops_owner_id"),
        Index("ix_shops_latitude_longitude", "latitude", "longitude"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(100))
    # E.164; the owner's number unless they give another. Used by "Call my shop".
    phone_number: Mapped[str] = mapped_column(String(16))
    full_address: Mapped[str] = mapped_column(String(500))
    latitude: Mapped[float] = mapped_column(Float)
    longitude: Mapped[float] = mapped_column(Float)
    # false hides the shop from search; customers who already trust it still see it.
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)
