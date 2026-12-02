from fastapi import APIRouter, Depends, Response
from sqlalchemy.orm import Session

from auth import functions
from auth.models import OtpPurpose, User
from auth.schema import (
    AuthSchema,
    LoginSchema,
    OtpSentSchema,
    RefreshTokenSchema,
    RegisterSchema,
    ResendOtpSchema,
    TokenSchema,
    UserSchema,
    VerifyOtpSchema,
)
from business_logic.auth import get_verified_user
from business_logic.common import customResponse, handled
from business_logic.constants import Messages
from business_logic.custom_types import common_schema
from database import get_db

router = APIRouter(prefix="/auth", tags=["Auth"])


@router.post("/register", response_model=common_schema(OtpSentSchema))
@handled
def register(body: RegisterSchema, response: Response, db: Session = Depends(get_db)):
    """Register step 1: save the details and send an OTP to the mobile number."""
    details = body.model_dump(include={"first_name", "last_name", "user_type"}, mode="json")
    data = functions.start_registration(db, body.mobile_number, details)
    return customResponse(response, Messages.OTP_SENT, data=data)


@router.post("/login", response_model=common_schema(OtpSentSchema))
@handled
def login(body: LoginSchema, response: Response, db: Session = Depends(get_db)):
    """Login step 1: send an OTP to a registered mobile number."""
    data = functions.start_login(db, body.mobile_number)
    return customResponse(response, Messages.OTP_SENT, data=data)


@router.post("/verify-otp", response_model=common_schema(AuthSchema))
@handled
def verify_otp(body: VerifyOtpSchema, response: Response, db: Session = Depends(get_db)):
    """Step 2 of register and login: verify the OTP and get the user and tokens."""
    data = functions.verify_otp(db, body.mobile_number, body.otp, body.purpose)
    msg = Messages.REGISTER_SUCCESS if body.purpose == OtpPurpose.REGISTER else Messages.LOGIN_SUCCESS
    return customResponse(response, msg, data=AuthSchema.model_validate(data))


@router.post("/resend-otp", response_model=common_schema(OtpSentSchema))
@handled
def resend_otp(body: ResendOtpSchema, response: Response, db: Session = Depends(get_db)):
    data = functions.resend_otp(db, body.mobile_number, body.purpose)
    return customResponse(response, Messages.OTP_SENT, data=data)


@router.post("/refresh-token", response_model=common_schema(TokenSchema))
@handled
def refresh_token(body: RefreshTokenSchema, response: Response, db: Session = Depends(get_db)):
    data = functions.refresh_tokens(db, body.refresh_token)
    return customResponse(response, Messages.TOKEN_REFRESHED, data=data)


@router.get("/me", response_model=common_schema(UserSchema))
@handled
def me(response: Response, user: User = Depends(get_verified_user)):
    return customResponse(response, Messages.PROFILE_FETCHED, data=UserSchema.model_validate(user))
