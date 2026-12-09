from fastapi import APIRouter, Depends, Response
from sqlalchemy.orm import Session

from auth import functions as auth_functions
from auth.models import User
from auth.schema import OtpSentSchema
from business_logic.auth import get_customer
from business_logic.common import customResponse, handled
from business_logic.constants import Messages
from business_logic.custom_types import MessageSchema, common_schema
from customers import functions
from customers.schema import (
    AddressInSchema,
    AddressSchema,
    AddressUpdateSchema,
    CustomerProfileSchema,
    DeleteAccountSchema,
    ProfileUpdateSchema,
    TrustedShopInSchema,
)
from database import get_db
from shops.schema import ShopSchema

router = APIRouter(prefix="/customer", tags=["Customer"])


# ---- Profile ----


@router.get("/profile", response_model=common_schema(CustomerProfileSchema))
@handled
def get_profile(response: Response, db: Session = Depends(get_db), user: User = Depends(get_customer)):
    """Everything the profile screen shows: name, number, trusted shop, order count, last order, addresses."""
    data = functions.get_profile(db, user)
    return customResponse(response, Messages.PROFILE_FETCHED, data=CustomerProfileSchema.model_validate(data))


@router.patch("/profile", response_model=common_schema(CustomerProfileSchema))
@handled
def update_profile(
    body: ProfileUpdateSchema,
    response: Response,
    db: Session = Depends(get_db),
    user: User = Depends(get_customer),
):
    data = functions.update_profile(db, user, body.model_dump(exclude_unset=True))
    return customResponse(response, Messages.PROFILE_UPDATED, data=CustomerProfileSchema.model_validate(data))


# ---- Addresses ----


@router.get("/addresses", response_model=common_schema(list[AddressSchema]))
@handled
def list_addresses(response: Response, db: Session = Depends(get_db), user: User = Depends(get_customer)):
    data = [AddressSchema.model_validate(a) for a in functions.list_addresses(db, user)]
    return customResponse(response, Messages.ADDRESSES_FETCHED, data=data)


@router.post("/addresses", response_model=common_schema(AddressSchema))
@handled
def add_address(
    body: AddressInSchema,
    response: Response,
    db: Session = Depends(get_db),
    user: User = Depends(get_customer),
):
    """Save an address (at most 3). The first one becomes the default."""
    address = functions.add_address(db, user, body.model_dump(mode="json"))
    return customResponse(response, Messages.ADDRESS_ADDED, data=AddressSchema.model_validate(address))


@router.patch("/addresses/{address_id}", response_model=common_schema(AddressSchema))
@handled
def update_address(
    address_id: int,
    body: AddressUpdateSchema,
    response: Response,
    db: Session = Depends(get_db),
    user: User = Depends(get_customer),
):
    changes = body.model_dump(exclude_unset=True, mode="json")
    address = functions.update_address(db, user, address_id, changes)
    return customResponse(response, Messages.ADDRESS_UPDATED, data=AddressSchema.model_validate(address))


@router.delete("/addresses/{address_id}", response_model=MessageSchema)
@handled
def delete_address(
    address_id: int, response: Response, db: Session = Depends(get_db), user: User = Depends(get_customer)
):
    """Delete an address. If it was the default, the oldest remaining one becomes the default."""
    functions.delete_address(db, user, address_id)
    return customResponse(response, Messages.ADDRESS_DELETED)


# ---- Trusted shop ----


@router.put("/trusted-shop", response_model=common_schema(ShopSchema))
@handled
def set_trusted_shop(
    body: TrustedShopInSchema,
    response: Response,
    db: Session = Depends(get_db),
    user: User = Depends(get_customer),
):
    """Choose (or change) the shop to order from. Find one with GET /shops/search."""
    shop = functions.set_trusted_shop(db, user, body.shop_id)
    return customResponse(response, Messages.TRUSTED_SHOP_SET, data=ShopSchema.model_validate(shop))


@router.delete("/trusted-shop", response_model=MessageSchema)
@handled
def remove_trusted_shop(
    response: Response, db: Session = Depends(get_db), user: User = Depends(get_customer)
):
    functions.remove_trusted_shop(db, user)
    return customResponse(response, Messages.TRUSTED_SHOP_REMOVED)


# ---- Delete account ----


@router.post("/delete-account/send-otp", response_model=common_schema(OtpSentSchema))
@handled
def send_delete_account_otp(
    response: Response, db: Session = Depends(get_db), user: User = Depends(get_customer)
):
    """Delete account step 1: send an OTP to the account's mobile number. Call again to resend."""
    data = auth_functions.send_delete_account_otp(db, user)
    return customResponse(response, Messages.OTP_SENT, data=data)


@router.post("/delete-account", response_model=MessageSchema)
@handled
def delete_account(
    body: DeleteAccountSchema,
    response: Response,
    db: Session = Depends(get_db),
    user: User = Depends(get_customer),
):
    """Delete account step 2: verify the OTP and delete the account permanently. The tokens stop
    working at once; the app should clear them and go to the welcome screen."""
    functions.delete_account(db, user, body.otp)
    return customResponse(response, Messages.ACCOUNT_DELETED)
