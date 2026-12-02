import re
from datetime import datetime
from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, field_validator

from auth.models import OtpPurpose, UserType
from business_logic.validators import normalize_mobile

Mobile = Annotated[str, Field(examples=["9876543210"]), AfterValidator(normalize_mobile)]
_NAME = re.compile(r"^[A-Za-z][A-Za-z .'-]*$")


class RegisterSchema(BaseModel):
    first_name: str = Field(min_length=1, max_length=50, examples=["Aman"])
    last_name: str = Field(min_length=1, max_length=50, examples=["Verma"])
    mobile_number: Mobile
    user_type: UserType

    @field_validator("first_name", "last_name", mode="before")
    @classmethod
    def _name(cls, value):
        value = " ".join(str(value).split()) if value is not None else value
        if value and not _NAME.fullmatch(value):
            raise ValueError("may only contain letters, spaces, . ' and -")
        return value


class LoginSchema(BaseModel):
    mobile_number: Mobile


class VerifyOtpSchema(BaseModel):
    mobile_number: Mobile
    otp: str = Field(pattern=r"^\d{4,8}$", examples=["123456"])
    purpose: OtpPurpose


class ResendOtpSchema(BaseModel):
    mobile_number: Mobile
    purpose: OtpPurpose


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
