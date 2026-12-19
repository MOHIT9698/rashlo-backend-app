from sqlalchemy import func, select
from sqlalchemy.orm import Session

from auth.models import User
from business_logic.constants import Messages
from business_logic.exceptions import CustomException
from business_logic.geo import bounding_box, distance_km
from config import get_settings
from shops.models import Shop
from shops.schema import ShopSchema
from utilis.logger import logger

# Two shops with the same name closer than this are taken to be one shop.
_SAME_SHOP_KM = 0.1


def _escape_like(text: str) -> str:
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _shops_near(
    db: Session, lat: float, lng: float, radius_km: float, query=None
) -> list[tuple[float, Shop]]:
    """(distance, shop) for active shops within ``radius_km``, nearest first."""
    min_lat, max_lat, min_lng, max_lng = bounding_box(lat, lng, radius_km)
    query = select(Shop) if query is None else query
    query = query.where(
        Shop.is_active.is_(True),
        Shop.latitude.between(min_lat, max_lat),
        Shop.longitude.between(min_lng, max_lng),
    )
    # The box is a coarse filter; the exact distance trims its corners and orders the result.
    nearby = []
    for shop in db.scalars(query):
        distance = distance_km(lat, lng, shop.latitude, shop.longitude)
        if distance <= radius_km:
            nearby.append((distance, shop))
    nearby.sort(key=lambda pair: (pair[0], pair[1].id))
    return nearby


def _nearby_item(distance: float, shop: Shop) -> dict:
    return {
        **ShopSchema.model_validate(shop).model_dump(),
        "distance_km": round(distance, 2),
        "delivers_here": distance <= shop.delivery_radius_km,
    }


def _filtered(q: str | None = None, verified_only: bool = False):
    query = select(Shop)
    if q and q.strip():
        query = query.where(Shop.name.ilike(f"%{_escape_like(q.strip())}%", escape="\\"))
    if verified_only:
        query = query.where(Shop.verified.is_(True))
    return query


def search_shops(
    db: Session,
    lat: float,
    lng: float,
    radius_km: float,
    q: str | None,
    verified_only: bool,
    limit: int,
    offset: int,
) -> dict:
    """Active shops within ``radius_km`` of a point, nearest first, optionally filtered by name."""
    nearby = _shops_near(db, lat, lng, radius_km, _filtered(q, verified_only))
    return {
        "items": [_nearby_item(d, shop) for d, shop in nearby[offset : offset + limit]],
        "total": len(nearby),
    }


def nearest_shop(db: Session, lat: float, lng: float, verified_only: bool) -> dict:
    """The closest active shop within the largest search radius."""
    nearby = _shops_near(
        db, lat, lng, get_settings().SHOP_SEARCH_MAX_RADIUS_KM, _filtered(None, verified_only)
    )
    if not nearby:
        raise CustomException(Messages.NO_SHOP_NEARBY)
    return _nearby_item(*nearby[0])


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
    """Create the store account's shop, or replace its details. A store's own shop is verified."""
    data["phone_number"] = data.get("phone_number") or owner.mobile_number
    shop = db.scalar(select(Shop).where(Shop.owner_id == owner.id).with_for_update())
    if shop is None:
        shop = Shop(owner_id=owner.id, verified=True, **data)
        db.add(shop)
    else:
        for key, value in data.items():
            setattr(shop, key, value)
    db.commit()
    logger.info("shops.saved shop_id=%s owner_id=%s", shop.id, owner.id)
    return shop


def add_local_shop(db: Session, customer: User, data: dict) -> Shop:
    """A customer lists a local shop that isn't on Rashloo yet. It starts unverified."""
    # Serialises one customer's adds, so parallel calls can't pass the limit.
    db.execute(select(User.id).where(User.id == customer.id).with_for_update())
    added = db.scalar(select(func.count()).select_from(Shop).where(Shop.added_by_id == customer.id))
    if added >= get_settings().MAX_SHOPS_ADDED_PER_CUSTOMER:
        raise CustomException(Messages.SHOP_ADD_LIMIT_REACHED)

    same_name = select(Shop).where(func.lower(Shop.name) == data["name"].lower())
    if _shops_near(db, data["latitude"], data["longitude"], _SAME_SHOP_KM, same_name):
        raise CustomException(Messages.SHOP_ALREADY_LISTED, field="name")

    shop = Shop(added_by_id=customer.id, verified=False, **data)
    db.add(shop)
    db.commit()
    logger.info("shops.added shop_id=%s added_by=%s", shop.id, customer.id)
    return shop
