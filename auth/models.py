from datetime import UTC, datetime
from enum import Enum

from sqlalchemy import JSON, Boolean, CheckConstraint, DateTime, Index, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from database import Base


def utcnow() -> datetime:
    return datetime.now(UTC)


class UserType(str, Enum):
    CUSTOMER = "customer"
    STORE = "store"


class OtpPurpose(str, Enum):
    REGISTER = "register"
    LOGIN = "login"
    # Confirms a signed-in customer's request to delete their account; never logs anyone in.
    DELETE_ACCOUNT = "delete_account"


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("user_type IN ('customer', 'store')", name="ck_users_user_type"),
        UniqueConstraint("mobile_number", name="uq_users_mobile_number"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    first_name: Mapped[str] = mapped_column(String(50))
    last_name: Mapped[str] = mapped_column(String(50))
    # E.164 (+919876543210); unique so one phone is one account.
    mobile_number: Mapped[str] = mapped_column(String(16))
    user_type: Mapped[str] = mapped_column(String(20))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class OtpRequest(Base):
    """One OTP sent to a mobile number. Only the newest row per (mobile, purpose) can be
    verified, so asking again quietly invalidates the older code. Rows are kept to
    enforce the hourly limit and as an audit trail."""

    __tablename__ = "otp_requests"
    __table_args__ = (
        Index("ix_otp_requests_mobile_purpose_created", "mobile_number", "purpose", "created_at"),
        CheckConstraint("purpose IN ('register', 'login', 'delete_account')", name="ck_otp_requests_purpose"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    mobile_number: Mapped[str] = mapped_column(String(16))
    purpose: Mapped[str] = mapped_column(String(20))
    # HMAC of the code, never the code itself.
    code_hash: Mapped[str] = mapped_column(String(64))
    # For a registration: the details (first/last name, user type) kept until the OTP is verified.
    payload: Mapped[dict | None] = mapped_column(JSON)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
