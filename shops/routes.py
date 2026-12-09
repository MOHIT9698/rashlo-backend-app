from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.orm import Session

from auth.models import User
from business_logic.auth import get_store_user, get_verified_user
from business_logic.common import customResponse, handled
from business_logic.constants import Messages
from business_logic.custom_types import common_schema
from config import get_settings
from database import get_db
from shops import functions
from shops.schema import ShopInSchema, ShopSchema, ShopSearchSchema

router = APIRouter(prefix="/shops", tags=["Shops"])
_settings = get_settings()


@router.get("/search", response_model=common_schema(ShopSearchSchema))
@handled
def search_shops(
    response: Response,
    latitude: float = Query(ge=-90, le=90, examples=[29.6857]),
    longitude: float = Query(ge=-180, le=180, examples=[76.9905]),
    radius_km: float = Query(
        _settings.SHOP_SEARCH_DEFAULT_RADIUS_KM, gt=0, le=_settings.SHOP_SEARCH_MAX_RADIUS_KM
    ),
    q: str | None = Query(None, max_length=100, description="Part of the shop name"),
    limit: int = Query(20, ge=1, le=50),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    user: User = Depends(get_verified_user),
):
    """Active shops near a point (the customer's location or a saved address), nearest first."""
    data = functions.search_shops(db, latitude, longitude, radius_km, q, limit, offset)
    return customResponse(response, Messages.SHOPS_FETCHED, data=data)


@router.get("/mine", response_model=common_schema(ShopSchema))
@handled
def get_my_shop(response: Response, db: Session = Depends(get_db), user: User = Depends(get_store_user)):
    """Store accounts: their own shop."""
    shop = functions.get_my_shop(db, user)
    return customResponse(response, Messages.SHOP_FETCHED, data=ShopSchema.model_validate(shop))


@router.put("/mine", response_model=common_schema(ShopSchema))
@handled
def save_my_shop(
    body: ShopInSchema,
    response: Response,
    db: Session = Depends(get_db),
    user: User = Depends(get_store_user),
):
    """Store accounts: create their shop, or replace its details. A shop needs a location to be found."""
    shop = functions.save_my_shop(db, user, body.model_dump())
    return customResponse(response, Messages.SHOP_SAVED, data=ShopSchema.model_validate(shop))


@router.get("/{shop_id}", response_model=common_schema(ShopSchema))
@handled
def get_shop(
    shop_id: int, response: Response, db: Session = Depends(get_db), user: User = Depends(get_verified_user)
):
    shop = functions.get_active_shop(db, shop_id)
    return customResponse(response, Messages.SHOP_FETCHED, data=ShopSchema.model_validate(shop))
