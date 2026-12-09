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


class ShopInSchema(BaseModel):
    """Create or update the signed-in store account's shop."""

    name: Annotated[str, Field(min_length=2, max_length=100), BeforeValidator(clean_text)] = Field(
        examples=["FreshMart Grocery"]
    )
    full_address: FullAddress
    latitude: Latitude
    longitude: Longitude
    phone_number: Mobile | None = Field(None, description="Defaults to the account's mobile number")
    is_active: bool = Field(True, description="false hides the shop from search")


class ShopSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    phone_number: str
    full_address: str
    latitude: float
    longitude: float
    is_active: bool


class NearbyShopSchema(ShopSchema):
    distance_km: float = Field(description="Straight-line distance from the searched point, 2 decimals")


class ShopSearchSchema(BaseModel):
    items: list[NearbyShopSchema]
    total: int = Field(description="Shops matching the search, across all pages")
