from sqlalchemy import select
from sqlalchemy.orm import Session

from auth.models import User
from business_logic.constants import Messages
from business_logic.exceptions import CustomException
from business_logic.geo import bounding_box, distance_km
from shops.models import Shop
from utilis.logger import logger


def _escape_like(text: str) -> str:
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def search_shops(
    db: Session, lat: float, lng: float, radius_km: float, q: str | None, limit: int, offset: int
) -> dict:
    """Active shops within ``radius_km`` of a point, nearest first, optionally filtered by name."""
    min_lat, max_lat, min_lng, max_lng = bounding_box(lat, lng, radius_km)
    query = select(Shop).where(
        Shop.is_active.is_(True),
        Shop.latitude.between(min_lat, max_lat),
        Shop.longitude.between(min_lng, max_lng),
    )
    if q and q.strip():
        query = query.where(Shop.name.ilike(f"%{_escape_like(q.strip())}%", escape="\\"))

    # The box is a coarse filter; the exact distance trims its corners and orders the result.
    nearby = []
    for shop in db.scalars(query):
        distance = distance_km(lat, lng, shop.latitude, shop.longitude)
        if distance <= radius_km:
            nearby.append((distance, shop))
    nearby.sort(key=lambda pair: (pair[0], pair[1].id))

    items = [
        {**_shop_dict(shop), "distance_km": round(distance, 2)}
        for distance, shop in nearby[offset : offset + limit]
    ]
    return {"items": items, "total": len(nearby)}


def _shop_dict(shop: Shop) -> dict:
    return {
        "id": shop.id,
        "name": shop.name,
        "phone_number": shop.phone_number,
        "full_address": shop.full_address,
        "latitude": shop.latitude,
        "longitude": shop.longitude,
        "is_active": shop.is_active,
    }


def get_active_shop(db: Session, shop_id: int) -> Shop:
    shop = db.get(Shop, shop_id)
    if shop is None or not shop.is_active:
        raise CustomException(Messages.SHOP_NOT_FOUND)
    return shop


def get_my_shop(db: Session, owner: User) -> Shop:
    shop = db.scalar(select(Shop).where(Shop.owner_id == owner.id))
    if shop is None:
        raise CustomException(Messages.SHOP_NOT_SET_UP)
    return shop


def save_my_shop(db: Session, owner: User, data: dict) -> Shop:
    """Create the store account's shop, or replace its details."""
    data["phone_number"] = data.get("phone_number") or owner.mobile_number
    shop = db.scalar(select(Shop).where(Shop.owner_id == owner.id).with_for_update())
    if shop is None:
        shop = Shop(owner_id=owner.id, **data)
        db.add(shop)
    else:
        for key, value in data.items():
            setattr(shop, key, value)
    db.commit()
    logger.info("shops.saved shop_id=%s owner_id=%s", shop.id, owner.id)
    return shop
