from typing import Annotated

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field

from auth.schema import Mobile
from business_logic.validators import clean_text

Latitude = Annotated[float, Field(ge=-90, le=90, examples=[29.6857])]
Longitude = Annotated[float, Field(ge=-180, le=180, examples=[76.9905])]
# Field before BeforeValidator, so a too-short value gets the plain "at least 5 characters" message.
FullAddress = Annotated[
    str,
    Field(min_length=5, max_length=500, examples=["House 12, Nissing Road, Karnal, Haryana"]),
    BeforeValidator(clean_text),
]
ShopName = Annotated[
    str, Field(min_length=2, max_length=100, examples=["FreshMart Grocery"]), BeforeValidator(clean_text)
]
CategoryId = Annotated[str, Field(min_length=1, max_length=50), BeforeValidator(clean_text)]
Categories = Annotated[
    list[CategoryId],
    Field(max_length=50, description="Catalog category ids", examples=[["atta", "oil", "spices"]]),
]


class ShopInSchema(BaseModel):
    """A store account creates or updates its own shop."""

    name: ShopName
    full_address: FullAddress
    latitude: Latitude
    longitude: Longitude
    phone_number: Mobile | None = Field(None, description="Defaults to the account's mobile number")
    delivery_radius_km: float = Field(5, gt=0, le=25, description="How far the shop delivers")
    open_now: bool = Field(True, description="false: the shop takes no new orders right now")
    categories_served: Categories = []
    is_active: bool = Field(True, description="false hides the shop from search")


class ShopAddSchema(BaseModel):
    """A customer adds a local shop that isn't listed yet."""

    name: ShopName
    full_address: FullAddress
    latitude: Latitude
    longitude: Longitude
    phone_number: Mobile | None = None
    categories_served: Categories = []


class ShopSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    phone_number: str | None
    full_address: str
    latitude: float
    longitude: float
    verified: bool = Field(description="true: the shop's owner is on Rashloo and takes orders in the app")
    delivery_radius_km: float
    open_now: bool
    categories_served: list[str]
    is_active: bool


class NearbyShopSchema(ShopSchema):
    distance_km: float = Field(description="Straight-line distance from the searched point, 2 decimals")
    delivers_here: bool = Field(description="true: the searched point is inside the shop's delivery radius")


class ShopSearchSchema(BaseModel):
    items: list[NearbyShopSchema]
    total: int = Field(description="Shops matching the search, across all pages")
