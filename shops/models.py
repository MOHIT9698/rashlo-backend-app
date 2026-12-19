from datetime import datetime

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Index, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from auth.models import utcnow
from database import Base


class Shop(Base):
    """A shop customers can find nearby and pick as their trusted shop.

    Two kinds: a store account's own shop (``owner_id`` set, ``verified`` true, takes orders in the
    app) and a local shop a customer added (``owner_id`` null, ``verified`` false, listed only until
    its owner joins: it can be chosen as trusted shop but can't take orders yet).
    """

    __tablename__ = "shops"
    __table_args__ = (
        # One shop per store account (many NULLs are fine: customer-added shops).
        UniqueConstraint("owner_id", name="uq_shops_owner_id"),
        Index("ix_shops_latitude_longitude", "latitude", "longitude"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    owner_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    # The customer who added it; null for a store's own shop, or once that customer deleted their account.
    added_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)
    name: Mapped[str] = mapped_column(String(100))
    # E.164. A store's shop: the owner's number unless they give another. Customer-added: optional.
    phone_number: Mapped[str | None] = mapped_column(String(16))
    full_address: Mapped[str] = mapped_column(String(500))
    latitude: Mapped[float] = mapped_column(Float)
    longitude: Mapped[float] = mapped_column(Float)
    # true only for a store account's own shop.
    verified: Mapped[bool] = mapped_column(Boolean, default=False)
    delivery_radius_km: Mapped[float] = mapped_column(Float, default=5)
    # The owner's "open now" switch; a closed shop takes no new orders.
    open_now: Mapped[bool] = mapped_column(Boolean, default=True)
    # Catalog category ids the shop sells, e.g. ["atta", "oil", "spices"].
    categories_served: Mapped[list] = mapped_column(JSON, default=list)
    # false hides the shop from search; customers who already trust it still see it.
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)
