from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, model_validator

from auth.schema import Name
from customers.models import AddressType
from shops.schema import FullAddress, Latitude, Longitude, ShopSchema

OTP = Annotated[str, Field(pattern=r"^\d{4,8}$", examples=["123456"])]


def _check_location_pair(model: BaseModel, latitude, longitude) -> None:
    sent = model.model_fields_set
    if ("latitude" in sent) != ("longitude" in sent) or (latitude is None) != (longitude is None):
        raise ValueError("latitude and longitude must be sent together")


class ProfileUpdateSchema(BaseModel):
    """Send only what changes. The mobile number can't be changed here."""

    first_name: Name | None = Field(None, examples=["Rohit"])
    last_name: Name | None = Field(None, examples=["Sharma"])

    @model_validator(mode="after")
    def _no_nulls(self):
        for key in self.model_fields_set:
            if getattr(self, key) is None:
                raise ValueError(f"{key} cannot be empty")
        return self


class AddressInSchema(BaseModel):
    address_type: AddressType = Field(examples=["home"])
    full_address: FullAddress
    latitude: Latitude | None = None
    longitude: Longitude | None = None
    is_default: bool = Field(False, description="The first address is always the default")

    @model_validator(mode="after")
    def _location(self):
        _check_location_pair(self, self.latitude, self.longitude)
        return self


class AddressUpdateSchema(BaseModel):
    """Send only what changes. ``is_default: true`` makes this the default address."""

    address_type: AddressType | None = None
    full_address: FullAddress | None = None
    latitude: Latitude | None = None
    longitude: Longitude | None = None
    is_default: bool | None = None

    @model_validator(mode="after")
    def _check(self):
        for key in ("address_type", "full_address", "is_default"):
            if key in self.model_fields_set and getattr(self, key) is None:
                raise ValueError(f"{key} cannot be empty")
        if {"latitude", "longitude"} & self.model_fields_set:
            _check_location_pair(self, self.latitude, self.longitude)
        return self


class AddressSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    address_type: AddressType
    full_address: str
    latitude: float | None
    longitude: float | None
    is_default: bool


class TrustedShopInSchema(BaseModel):
    shop_id: int = Field(gt=0, examples=[1])


class OrderShopSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str


class LastOrderSchema(BaseModel):
    id: int
    trusted_shop: OrderShopSchema | None = Field(description="The shop the order went to; null if it closed")
    order_date: datetime


class CustomerProfileSchema(BaseModel):
    id: int
    first_name: str
    last_name: str
    mobile_number: str
    trusted_shop: ShopSchema | None = Field(description="null: the customer must choose one to order")
    my_orders_count: int
    last_order: LastOrderSchema | None
    addresses: list[AddressSchema] = Field(description="Default first")


class DeleteAccountSchema(BaseModel):
    otp: OTP
