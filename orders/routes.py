from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.orm import Session

from auth.models import User
from business_logic.auth import get_customer, get_store_user
from business_logic.common import customResponse, handled
from business_logic.constants import Messages
from business_logic.custom_types import common_schema
from database import get_db
from orders import functions
from orders.models import OrderStatus
from orders.schema import (
    OrderAcceptSchema,
    OrderCreateSchema,
    OrderListSchema,
    OrderSchema,
    OrderStatusChangeSchema,
    StoreOrderListSchema,
    StoreOrderSchema,
)

customer_router = APIRouter(prefix="/customer/orders", tags=["Customer orders"])
store_router = APIRouter(prefix="/shops/mine/orders", tags=["Store orders"])


# ---- Customer ----


@customer_router.post("", response_model=common_schema(OrderSchema))
@handled
def create_order(
    body: OrderCreateSchema,
    response: Response,
    db: Session = Depends(get_db),
    user: User = Depends(get_customer),
):
    """Place an order from the cart with the trusted shop, for delivery (address + time slot) or pickup.
    Prices stay null until the shop accepts."""
    data = functions.create_order(db, user, body.model_dump(mode="json"))
    return customResponse(response, Messages.ORDER_PLACED, data=OrderSchema.model_validate(data))


@customer_router.get("", response_model=common_schema(OrderListSchema))
@handled
def list_orders(
    response: Response,
    status: OrderStatus | None = Query(None),
    limit: int = Query(20, ge=1, le=50),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    user: User = Depends(get_customer),
):
    """Order history, newest first."""
    data = functions.list_my_orders(db, user, status.value if status else None, limit, offset)
    return customResponse(response, Messages.ORDERS_FETCHED, data=OrderListSchema.model_validate(data))


@customer_router.get("/{order_id}", response_model=common_schema(OrderSchema))
@handled
def get_order(
    order_id: int, response: Response, db: Session = Depends(get_db), user: User = Depends(get_customer)
):
    data = functions.get_my_order(db, user, order_id)
    return customResponse(response, Messages.ORDER_FETCHED, data=OrderSchema.model_validate(data))


@customer_router.post("/{order_id}/cancel", response_model=common_schema(OrderSchema))
@handled
def cancel_order(
    order_id: int, response: Response, db: Session = Depends(get_db), user: User = Depends(get_customer)
):
    """Cancel an order the shop hasn't accepted yet."""
    data = functions.cancel_my_order(db, user, order_id)
    return customResponse(response, Messages.ORDER_CANCELLED, data=OrderSchema.model_validate(data))


# ---- Store ----


@store_router.get("", response_model=common_schema(StoreOrderListSchema))
@handled
def list_shop_orders(
    response: Response,
    status: OrderStatus | None = Query(None),
    limit: int = Query(20, ge=1, le=50),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    user: User = Depends(get_store_user),
):
    """Orders sent to the store's shop, newest first."""
    data = functions.list_shop_orders(db, user, status.value if status else None, limit, offset)
    return customResponse(response, Messages.ORDERS_FETCHED, data=StoreOrderListSchema.model_validate(data))


@store_router.get("/{order_id}", response_model=common_schema(StoreOrderSchema))
@handled
def get_shop_order(
    order_id: int, response: Response, db: Session = Depends(get_db), user: User = Depends(get_store_user)
):
    data = functions.get_shop_order(db, user, order_id)
    return customResponse(response, Messages.ORDER_FETCHED, data=StoreOrderSchema.model_validate(data))


@store_router.post("/{order_id}/accept", response_model=common_schema(StoreOrderSchema))
@handled
def accept_order(
    order_id: int,
    body: OrderAcceptSchema,
    response: Response,
    db: Session = Depends(get_db),
    user: User = Depends(get_store_user),
):
    """Price every item, set the delivery fee and accept a placed order."""
    prices = [item.model_dump() for item in body.items]
    data = functions.accept_order(db, user, order_id, prices, body.delivery_fee)
    return customResponse(response, Messages.ORDER_ACCEPTED, data=StoreOrderSchema.model_validate(data))


@store_router.post("/{order_id}/status", response_model=common_schema(StoreOrderSchema))
@handled
def change_status(
    order_id: int,
    body: OrderStatusChangeSchema,
    response: Response,
    db: Session = Depends(get_db),
    user: User = Depends(get_store_user),
):
    """Delivery: accepted → out_for_delivery → delivered. Pickup: accepted → ready_for_pickup → delivered
    (collected). placed or accepted → cancelled; a pickup order can also be cancelled while ready."""
    data = functions.change_order_status(db, user, order_id, body.status.value)
    return customResponse(response, Messages.ORDER_STATUS_UPDATED, data=StoreOrderSchema.model_validate(data))
