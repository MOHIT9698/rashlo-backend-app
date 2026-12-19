from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from auth.models import User
from business_logic.constants import Messages
from business_logic.exceptions import CustomException
from business_logic.geo import distance_km
from customers.functions import own_address, trusted_shop_of
from orders.models import DeliverySlot, FulfillmentType, Order, OrderItem, OrderStatus
from shops.functions import get_my_shop
from utilis.logger import logger

# The moves a shop can make with POST .../status, by fulfilment type; placed → accepted goes through accept.
_SHOP_MOVES = {
    FulfillmentType.DELIVERY.value: {
        OrderStatus.PLACED.value: {OrderStatus.CANCELLED.value},
        OrderStatus.ACCEPTED.value: {OrderStatus.OUT_FOR_DELIVERY.value, OrderStatus.CANCELLED.value},
        OrderStatus.OUT_FOR_DELIVERY.value: {OrderStatus.DELIVERED.value},
    },
    FulfillmentType.PICKUP.value: {
        OrderStatus.PLACED.value: {OrderStatus.CANCELLED.value},
        OrderStatus.ACCEPTED.value: {OrderStatus.READY_FOR_PICKUP.value, OrderStatus.CANCELLED.value},
        # Cancelled here when the customer never comes.
        OrderStatus.READY_FOR_PICKUP.value: {OrderStatus.DELIVERED.value, OrderStatus.CANCELLED.value},
    },
}


def _as_utc(value: datetime) -> datetime:
    # SQLite gives back naive datetimes; Postgres gives them in the session's time zone.
    return value.astimezone(UTC) if value.tzinfo else value.replace(tzinfo=UTC)


def _money(value) -> float | None:
    return None if value is None else float(value)


def summary(order: Order) -> dict:
    return {
        "id": order.id,
        "order_number": order.order_number,
        "shop_id": order.shop_id,
        "shop_name": order.shop_name,
        "status": order.status,
        "order_date": _as_utc(order.created_at),
        "item_count": len(order.items),
        "amount": _money(order.amount),
    }


def detail(order: Order) -> dict:
    items = [
        {
            "id": item.id,
            "item_id": item.item_id,
            "item_name": item.item_name,
            "category_id": item.category_id,
            "brand": item.brand,
            "quantity": item.quantity,
            "count": item.count,
            "is_custom": item.is_custom,
            "price": _money(item.price),
            "line_total": None if item.price is None else float(item.price * item.count),
        }
        for item in order.items
    ]
    return {
        **summary(order),
        "payment_method": order.payment_method,
        "fulfillment_type": order.fulfillment_type,
        "delivery_slot": order.delivery_slot,
        "delivery_address_type": order.delivery_address_type,
        "delivery_address": order.delivery_address,
        "note": order.note,
        "items": items,
        "items_total": _money(order.items_total),
        "delivery_fee": _money(order.delivery_fee),
        "updated_at": _as_utc(order.updated_at),
    }


def _with_customer(db: Session, order: Order, data: dict) -> dict:
    customer = db.get(User, order.customer_id) if order.customer_id else None
    data["customer"] = (
        {
            "first_name": customer.first_name,
            "last_name": customer.last_name,
            "mobile_number": customer.mobile_number,
        }
        if customer
        else None
    )
    return data


def _page(db: Session, query, limit: int, offset: int) -> tuple[list[Order], int]:
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    orders = db.scalars(query.order_by(Order.created_at.desc(), Order.id.desc()).limit(limit).offset(offset))
    return list(orders), total


# ---- Customer ----


def _delivery_details(db: Session, customer: User, shop, data: dict) -> dict:
    """The order's delivery columns: a saved address within the shop's radius, and a time slot."""
    if data.get("address_id") is None:
        raise CustomException(Messages.ADDRESS_REQUIRED, field="address_id")
    address = own_address(db, customer, data["address_id"])
    if address.latitude is not None and address.longitude is not None:
        away = distance_km(shop.latitude, shop.longitude, address.latitude, address.longitude)
        if away > shop.delivery_radius_km:
            raise CustomException(Messages.OUTSIDE_DELIVERY_AREA, field="address_id")
    return {
        "delivery_slot": data.get("delivery_slot") or DeliverySlot.ASAP.value,
        "delivery_address_type": address.address_type,
        "delivery_address": address.full_address,
        "delivery_latitude": address.latitude,
        "delivery_longitude": address.longitude,
    }


def create_order(db: Session, customer: User, data: dict) -> dict:
    """Place an order with the customer's trusted shop: delivered to a saved address in a time slot,
    or picked up from the shop."""
    pickup = data["fulfillment_type"] == FulfillmentType.PICKUP.value
    if pickup and (data.get("address_id") is not None or data.get("delivery_slot") is not None):
        raise CustomException(
            Messages.PICKUP_NO_ADDRESS,
            field="address_id" if data.get("address_id") is not None else "delivery_slot",
        )

    shop = trusted_shop_of(db, customer)
    if shop is None:
        raise CustomException(Messages.TRUSTED_SHOP_REQUIRED)
    if shop.owner_id is None or not shop.verified:
        raise CustomException(Messages.SHOP_NOT_ON_APP)
    if not shop.is_active or not shop.open_now:
        raise CustomException(Messages.SHOP_CLOSED)

    delivery = {} if pickup else _delivery_details(db, customer, shop, data)

    order = Order(
        customer_id=customer.id,
        shop_id=shop.id,
        shop_name=shop.name,
        status=OrderStatus.PLACED.value,
        payment_method=data["payment_method"],
        fulfillment_type=data["fulfillment_type"],
        note=data.get("note"),
        **delivery,
        items=[OrderItem(**line) for line in data["items"]],
    )
    db.add(order)
    db.commit()
    logger.info("orders.placed order_id=%s customer_id=%s shop_id=%s", order.id, customer.id, shop.id)
    return detail(order)


def list_my_orders(db: Session, customer: User, status: str | None, limit: int, offset: int) -> dict:
    query = select(Order).where(Order.customer_id == customer.id)
    if status:
        query = query.where(Order.status == status)
    orders, total = _page(db, query, limit, offset)
    return {"items": [summary(o) for o in orders], "total": total}


def _customer_order(db: Session, customer: User, order_id: int, lock: bool = False) -> Order:
    query = select(Order).where(Order.id == order_id, Order.customer_id == customer.id)
    order = db.scalar(query.with_for_update() if lock else query)
    if order is None:
        raise CustomException(Messages.ORDER_NOT_FOUND)
    return order


def get_my_order(db: Session, customer: User, order_id: int) -> dict:
    return detail(_customer_order(db, customer, order_id))


def cancel_my_order(db: Session, customer: User, order_id: int) -> dict:
    """A customer can cancel only until the shop accepts."""
    order = _customer_order(db, customer, order_id, lock=True)
    if order.status != OrderStatus.PLACED.value:
        raise CustomException(Messages.ORDER_CANNOT_CANCEL)
    order.status = OrderStatus.CANCELLED.value
    db.commit()
    logger.info("orders.cancelled_by_customer order_id=%s", order.id)
    return detail(order)


# ---- Store ----


def list_shop_orders(db: Session, owner: User, status: str | None, limit: int, offset: int) -> dict:
    shop = get_my_shop(db, owner)
    query = select(Order).where(Order.shop_id == shop.id)
    if status:
        query = query.where(Order.status == status)
    orders, total = _page(db, query, limit, offset)
    return {"items": [_with_customer(db, o, summary(o)) for o in orders], "total": total}


def _shop_order(db: Session, owner: User, order_id: int, lock: bool = False) -> Order:
    shop = get_my_shop(db, owner)
    query = select(Order).where(Order.id == order_id, Order.shop_id == shop.id)
    order = db.scalar(query.with_for_update() if lock else query)
    if order is None:
        raise CustomException(Messages.ORDER_NOT_FOUND)
    return order


def get_shop_order(db: Session, owner: User, order_id: int) -> dict:
    order = _shop_order(db, owner, order_id)
    return _with_customer(db, order, detail(order))


def accept_order(db: Session, owner: User, order_id: int, prices: list[dict], delivery_fee: Decimal) -> dict:
    """The shop prices every line, sets the delivery fee and accepts the order."""
    order = _shop_order(db, owner, order_id, lock=True)
    if order.status != OrderStatus.PLACED.value:
        raise CustomException(Messages.INVALID_STATUS_CHANGE)

    if order.fulfillment_type == FulfillmentType.PICKUP.value and delivery_fee:
        raise CustomException(Messages.PICKUP_NO_DELIVERY_FEE, field="delivery_fee")

    price_by_item = {p["id"]: p["price"] for p in prices}
    if len(price_by_item) != len(prices) or set(price_by_item) != {item.id for item in order.items}:
        raise CustomException(Messages.ORDER_PRICES_REQUIRED, field="items")

    items_total = Decimal(0)
    for item in order.items:
        item.price = price_by_item[item.id]
        items_total += item.price * item.count
    order.items_total = items_total
    order.delivery_fee = delivery_fee
    order.amount = items_total + delivery_fee
    order.status = OrderStatus.ACCEPTED.value
    db.commit()
    logger.info("orders.accepted order_id=%s", order.id)
    return _with_customer(db, order, detail(order))


def change_order_status(db: Session, owner: User, order_id: int, status: str) -> dict:
    order = _shop_order(db, owner, order_id, lock=True)
    if status not in _SHOP_MOVES[order.fulfillment_type].get(order.status, set()):
        raise CustomException(Messages.INVALID_STATUS_CHANGE, field="status")
    order.status = status
    db.commit()
    logger.info("orders.status order_id=%s status=%s", order.id, status)
    return _with_customer(db, order, detail(order))
