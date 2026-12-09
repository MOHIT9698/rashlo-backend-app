from datetime import datetime
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, BeforeValidator, ConfigDict, Field

from auth.models import OtpPurpose, UserType
from business_logic.validators import clean_name, normalize_mobile

Mobile = Annotated[str, Field(examples=["9876543210"]), AfterValidator(normalize_mobile)]
Name = Annotated[str, Field(min_length=1, max_length=50), BeforeValidator(clean_name)]


def _register_or_login(value):
    if value not in (OtpPurpose.REGISTER, OtpPurpose.LOGIN, "register", "login"):
        raise ValueError("must be register or login")
    return value


# The purposes the public auth endpoints take; a delete-account OTP never goes through them.
AuthPurpose = Annotated[Literal[OtpPurpose.REGISTER, OtpPurpose.LOGIN], BeforeValidator(_register_or_login)]


class RegisterSchema(BaseModel):
    first_name: Name = Field(examples=["Aman"])
    last_name: Name = Field(examples=["Verma"])
    mobile_number: Mobile
    user_type: UserType


class LoginSchema(BaseModel):
    mobile_number: Mobile


class VerifyOtpSchema(BaseModel):
    mobile_number: Mobile
    otp: str = Field(pattern=r"^\d{4,8}$", examples=["123456"])
    purpose: AuthPurpose


class ResendOtpSchema(BaseModel):
    mobile_number: Mobile
    purpose: AuthPurpose


class RefreshTokenSchema(BaseModel):
    refresh_token: str = Field(min_length=1)


class OtpSentSchema(BaseModel):
    sent_to: str = Field(description="The number, masked: +91******3210")
    purpose: OtpPurpose
    expires_in: int = Field(description="Seconds until the OTP expires")
    resend_in: int = Field(description="Seconds before another OTP can be requested")


class UserSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    first_name: str
    last_name: str
    mobile_number: str
    user_type: UserType
    is_active: bool
    created_at: datetime


class TokenSchema(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "Bearer"
    expires_in: int = Field(description="Seconds until the access token expires")


class AuthSchema(TokenSchema):
    user: UserSchema
