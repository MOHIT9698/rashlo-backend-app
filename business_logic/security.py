"""Access/refresh tokens (JWT) and OTP generation/hashing."""

import hashlib
import hmac
import secrets
from datetime import UTC, datetime, timedelta

import jwt

from business_logic.exceptions import TokenExpired
from config import get_settings

ACCESS = "access"
REFRESH = "refresh"


def _token(user_id: int, user_type: str, kind: str, lifetime: timedelta) -> str:
    settings = get_settings()
    now = datetime.now(UTC)
    claims = {
        "sub": str(user_id),
        "user_type": user_type,
        "type": kind,
        "iat": now,
        "exp": now + lifetime,
        "jti": secrets.token_hex(8),
    }
    return jwt.encode(claims, settings.SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def issue_tokens(user_id: int, user_type: str) -> dict:
    settings = get_settings()
    return {
        "access_token": _token(user_id, user_type, ACCESS, timedelta(minutes=settings.ACCESS_TOKEN_MINUTES)),
        "refresh_token": _token(user_id, user_type, REFRESH, timedelta(days=settings.REFRESH_TOKEN_DAYS)),
        "token_type": "Bearer",
        "expires_in": settings.ACCESS_TOKEN_MINUTES * 60,
    }


def decode_token(token: str, kind: str) -> int:
    """The user id in a valid token of ``kind``; anything else is 403 Token Expired."""
    settings = get_settings()
    try:
        claims = jwt.decode(
            token,
            settings.SECRET_KEY,
            algorithms=[settings.JWT_ALGORITHM],
            options={"require": ["sub", "exp", "type"]},
        )
        # A refresh token must never work as an access token, and the other way round.
        if claims["type"] != kind:
            raise TokenExpired()
        return int(claims["sub"])
    except (jwt.PyJWTError, ValueError) as e:
        raise TokenExpired() from e


def new_otp() -> str:
    settings = get_settings()
    if settings.SMS_PROVIDER == "mock":
        return settings.OTP_MOCK_CODE
    return "".join(secrets.choice("0123456789") for _ in range(settings.OTP_LENGTH))


def hash_otp(mobile: str, code: str) -> str:
    """Keyed hash so a database leak does not reveal live OTPs."""
    key = get_settings().SECRET_KEY.encode()
    return hmac.new(key, f"{mobile}:{code}".encode(), hashlib.sha256).hexdigest()


def otp_matches(mobile: str, code: str, stored_hash: str) -> bool:
    return hmac.compare_digest(hash_otp(mobile, code), stored_hash)
