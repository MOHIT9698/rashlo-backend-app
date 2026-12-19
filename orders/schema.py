from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, BeforeValidator, Field

from business_logic.validators import clean_text
from orders.models import DeliverySlot, FulfillmentType, OrderStatus, PaymentMethod

Text = BeforeValidator(clean_text)


def _blank_to_none(value):
    """An empty or all-space optional field ("brand": "") means it wasn't given."""
    value = clean_text(value)
    return value or None


BlankIsNone = BeforeValidator(_blank_to_none)
Money = Annotated[Decimal, Field(ge=0, le=1_000_000, max_digits=9, decimal_places=2, examples=[420])]


class CartLineSchema(BaseModel):
    """One cart entry. Mirrors the app's CartEntry, in snake_case; its line ``id`` isn't needed."""

    item_id: Annotated[str | None, Field(max_length=64), BlankIsNone] = Field(
        None,
        description="Catalog item id; leave out for an item the customer typed in",
        examples=["rice-basmati"],
    )
    item_name: Annotated[str, Field(min_length=1, max_length=100), Text] = Field(examples=["Basmati Rice"])
    category_id: Annotated[str, Field(min_length=1, max_length=50), Text] = Field(examples=["rice"])
    brand: Annotated[str | None, Field(max_length=50), BlankIsNone] = Field(
        None, description="Optional; leave out, null or empty for no brand", examples=["India Gate"]
    )
    quantity: Annotated[str, Field(min_length=1, max_length=30), Text] = Field(
        description="Pack size", examples=["5kg"]
    )
    count: int = Field(ge=1, le=99, description="Number of packs", examples=[1])
    is_custom: bool = False


class OrderCreateSchema(BaseModel):
    fulfillment_type: FulfillmentType = Field(
        FulfillmentType.DELIVERY, description="delivery to a saved address, or pickup from the shop"
    )
    address_id: int | None = Field(
        None,
        gt=0,
        description="Delivery: one of the customer's saved addresses. Pickup: leave out",
        examples=[1],
    )
    delivery_slot: DeliverySlot | None = Field(
        None, description="Delivery: asap (default), afternoon or evening. Pickup: leave out"
    )
    items: list[CartLineSchema] = Field(min_length=1, max_length=50)
    payment_method: PaymentMethod = Field(
        PaymentMethod.CASH_ON_DELIVERY, description="online is recorded only; no payment is taken yet"
    )
    note: Annotated[str, Field(max_length=500), Text] | None = Field(
        None, description="For the shop", examples=["Please ring the bell"]
    )


class OrderItemSchema(BaseModel):
    id: int
    item_id: str | None
    item_name: str
    category_id: str
    brand: str | None
    quantity: str
    count: int
    is_custom: bool
    price: float | None = Field(description="Price of one pack; null until the shop accepts")
    line_total: float | None = Field(description="price × count; null until the shop accepts")


class OrderSummarySchema(BaseModel):
    id: int
    order_number: str = Field(examples=["ORD-10001"])
    shop_id: int | None
    shop_name: str
    status: OrderStatus
    order_date: datetime
    item_count: int = Field(description="Number of lines in the order")
    amount: float | None = Field(description="Total to pay; null until the shop accepts")


class OrderSchema(OrderSummarySchema):
    payment_method: PaymentMethod
    fulfillment_type: FulfillmentType
    delivery_slot: DeliverySlot | None = Field(description="null for pickup")
    delivery_address_type: str | None
    delivery_address: str | None
    note: str | None
    items: list[OrderItemSchema]
    items_total: float | None
    delivery_fee: float | None
    updated_at: datetime


class OrderListSchema(BaseModel):
    items: list[OrderSummarySchema]
    total: int


class OrderCustomerSchema(BaseModel):
    first_name: str
    last_name: str
    mobile_number: str


class StoreOrderSummarySchema(OrderSummarySchema):
    customer: OrderCustomerSchema | None = Field(description="null if the customer deleted their account")


class StoreOrderSchema(OrderSchema):
    customer: OrderCustomerSchema | None


class StoreOrderListSchema(BaseModel):
    items: list[StoreOrderSummarySchema]
    total: int


class ItemPriceSchema(BaseModel):
    id: int = Field(gt=0, description="The order item's id")
    price: Money


class OrderAcceptSchema(BaseModel):
    items: list[ItemPriceSchema] = Field(min_length=1, description="A price for every item in the order")
    delivery_fee: Money = Field(Decimal(0), description="Must be 0 (or left out) for pickup orders")


def _shop_status(value):
    if value not in ("out_for_delivery", "ready_for_pickup", "delivered", "cancelled"):
        raise ValueError("must be out_for_delivery, ready_for_pickup, delivered or cancelled")
    return value


class OrderStatusChangeSchema(BaseModel):
    status: Annotated[
        Literal[
            OrderStatus.OUT_FOR_DELIVERY,
            OrderStatus.READY_FOR_PICKUP,
            OrderStatus.DELIVERED,
            OrderStatus.CANCELLED,
        ],
        BeforeValidator(_shop_status),
    ]
