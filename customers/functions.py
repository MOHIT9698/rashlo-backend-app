from datetime import UTC, datetime

from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session

from auth.functions import consume_otp, send_delete_account_otp
from auth.models import OtpPurpose, OtpRequest, User
from business_logic.constants import Messages
from business_logic.exceptions import CustomException
from config import get_settings
from customers.models import Address, TrustedShop
from orders.models import ACTIVE_STATUSES, Order
from shops.functions import get_active_shop
from shops.models import Shop
from utilis.logger import logger

# ---- Profile ----


def _as_utc(value: datetime) -> datetime:
    # SQLite gives back naive datetimes; Postgres gives them in the session's time zone.
    return value.astimezone(UTC) if value.tzinfo else value.replace(tzinfo=UTC)


def trusted_shop_of(db: Session, user: User) -> Shop | None:
    return db.scalar(
        select(Shop)
        .join(TrustedShop, TrustedShop.shop_id == Shop.id)
        .where(TrustedShop.customer_id == user.id)
    )


def get_profile(db: Session, user: User) -> dict:
    trusted_shop = trusted_shop_of(db, user)
    orders_count = db.scalar(select(func.count()).select_from(Order).where(Order.customer_id == user.id))
    last = db.scalar(
        select(Order).where(Order.customer_id == user.id).order_by(Order.created_at.desc(), Order.id.desc())
    )
    last_order = None
    if last is not None:
        # The shop as it was named on the order; null once that shop no longer exists.
        last_shop = {"id": last.shop_id, "name": last.shop_name} if last.shop_id else None
        last_order = {"id": last.id, "trusted_shop": last_shop, "order_date": _as_utc(last.created_at)}

    return {
        "id": user.id,
        "first_name": user.first_name,
        "last_name": user.last_name,
        "mobile_number": user.mobile_number,
        "trusted_shop": trusted_shop,
        "my_orders_count": orders_count,
        "last_order": last_order,
        "addresses": list_addresses(db, user),
    }


def update_profile(db: Session, user: User, changes: dict) -> dict:
    for key, value in changes.items():
        setattr(user, key, value)
    db.commit()
    logger.info("customers.profile_updated user_id=%s", user.id)
    return get_profile(db, user)


# ---- Addresses ----


def list_addresses(db: Session, user: User) -> list[Address]:
    return list(
        db.scalars(
            select(Address)
            .where(Address.customer_id == user.id)
            .order_by(Address.is_default.desc(), Address.created_at, Address.id)
        )
    )


def _lock_customer(db: Session, user: User) -> None:
    # Serialises address changes for one customer, so two parallel adds can't pass the limit
    # and two parallel "make default" calls can't leave two defaults.
    db.execute(select(User.id).where(User.id == user.id).with_for_update())


def own_address(db: Session, user: User, address_id: int) -> Address:
    address = db.scalar(select(Address).where(Address.id == address_id, Address.customer_id == user.id))
    if address is None:
        raise CustomException(Messages.ADDRESS_NOT_FOUND)
    return address


def _clear_default(db: Session, user: User) -> None:
    db.execute(
        update(Address)
        .where(Address.customer_id == user.id, Address.is_default.is_(True))
        .values(is_default=False)
    )


def add_address(db: Session, user: User, data: dict) -> Address:
    _lock_customer(db, user)
    count = db.scalar(select(func.count()).select_from(Address).where(Address.customer_id == user.id))
    if count >= get_settings().MAX_CUSTOMER_ADDRESSES:
        raise CustomException(Messages.ADDRESS_LIMIT_REACHED)

    data["is_default"] = data.get("is_default") or count == 0
    if data["is_default"]:
        _clear_default(db, user)
    address = Address(customer_id=user.id, **data)
    db.add(address)
    db.commit()
    logger.info("customers.address_added user_id=%s address_id=%s", user.id, address.id)
    return address


def update_address(db: Session, user: User, address_id: int, changes: dict) -> Address:
    _lock_customer(db, user)
    address = own_address(db, user, address_id)
    make_default = changes.pop("is_default", None)
    if make_default is False and address.is_default:
        raise CustomException(Messages.DEFAULT_ADDRESS_REQUIRED, field="is_default")
    if make_default and not address.is_default:
        _clear_default(db, user)
        address.is_default = True
    for key, value in changes.items():
        setattr(address, key, value)
    db.commit()
    return address


def delete_address(db: Session, user: User, address_id: int) -> None:
    _lock_customer(db, user)
    address = own_address(db, user, address_id)
    was_default = address.is_default
    db.delete(address)
    db.flush()
    if was_default:
        # The oldest remaining address takes over, so there is always a default.
        oldest = db.scalar(
            select(Address).where(Address.customer_id == user.id).order_by(Address.created_at, Address.id)
        )
        if oldest is not None:
            oldest.is_default = True
    db.commit()
    logger.info("customers.address_deleted user_id=%s address_id=%s", user.id, address_id)


# ---- Trusted shop ----


def set_trusted_shop(db: Session, user: User, shop_id: int) -> Shop:
    shop = get_active_shop(db, shop_id)
    trusted = db.get(TrustedShop, user.id)
    if trusted is None:
        db.add(TrustedShop(customer_id=user.id, shop_id=shop.id))
    else:
        trusted.shop_id = shop.id
    db.commit()
    logger.info("customers.trusted_shop_set user_id=%s shop_id=%s", user.id, shop.id)
    return shop


def remove_trusted_shop(db: Session, user: User) -> None:
    db.execute(delete(TrustedShop).where(TrustedShop.customer_id == user.id))
    db.commit()


# ---- Delete account ----


def _ensure_no_active_orders(db: Session, user: User) -> None:
    active = db.scalar(
        select(func.count())
        .select_from(Order)
        .where(Order.customer_id == user.id, Order.status.in_(ACTIVE_STATUSES))
    )
    if active:
        raise CustomException(Messages.ACTIVE_ORDERS_EXIST)


def request_account_deletion(db: Session, user: User) -> dict:
    """Step 1: refuse early if orders are still moving, so no SMS is wasted; else send the OTP."""
    _ensure_no_active_orders(db, user)
    return send_delete_account_otp(db, user)


def delete_account(db: Session, user: User, code: str) -> None:
    """Permanently delete the customer and everything that identifies them. Their orders stay
    with the shops for their records, with the customer and delivery details cleared."""
    _ensure_no_active_orders(db, user)
    consume_otp(db, user.mobile_number, code, OtpPurpose.DELETE_ACCOUNT)
    user_id = user.id
    db.execute(
        update(Order)
        .where(Order.customer_id == user_id)
        .values(
            customer_id=None,
            delivery_address=None,
            delivery_latitude=None,
            delivery_longitude=None,
            note=None,
        )
    )
    db.execute(update(Shop).where(Shop.added_by_id == user_id).values(added_by_id=None))
    db.execute(delete(Address).where(Address.customer_id == user_id))
    db.execute(delete(TrustedShop).where(TrustedShop.customer_id == user_id))
    db.execute(delete(OtpRequest).where(OtpRequest.mobile_number == user.mobile_number))
    db.delete(user)
    db.commit()
    logger.info("customers.account_deleted user_id=%s", user_id)
