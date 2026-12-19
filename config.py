from functools import lru_cache
from typing import Literal

from fastapi.middleware.cors import CORSMiddleware
from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Every setting, read from the environment (``.env`` locally). See docs/CONFIGURATION.md."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    APP_NAME: str = "Rashloo"
    ENV: Literal["local", "dev", "staging", "prod"] = "local"
    DEBUG: bool = False

    DB_HOST: str | None = None
    DB_PORT: int | None = None
    DB_USER: str | None = None
    DB_PASSWORD: str | None = None
    DB_DATABASE: str | None = None
    # Set only to point at a different engine, e.g. SQLite in tests.
    DATABASE_URL: str | None = None

    CORS_ORIGINS: list[str] = ["http://localhost:3000"]

    # Signs the access/refresh tokens and keys the OTP hashes.
    SECRET_KEY: str
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_MINUTES: int = 15 * 24 * 60  # 15 days
    REFRESH_TOKEN_DAYS: int = 30

    # A 10-digit number without a country code gets this one.
    DEFAULT_COUNTRY_CODE: str = "+91"

    OTP_LENGTH: int = 6
    OTP_EXPIRY_SECONDS: int = 300
    OTP_MAX_ATTEMPTS: int = 5
    OTP_RESEND_SECONDS: int = 30
    OTP_MAX_PER_HOUR: int = 5

    # The most addresses one customer can save.
    MAX_CUSTOMER_ADDRESSES: int = 3
    # Shop search: radius used when the app sends none, and the largest allowed.
    SHOP_SEARCH_DEFAULT_RADIUS_KM: float = 5
    SHOP_SEARCH_MAX_RADIUS_KM: float = 25
    # Most local shops one customer can add (stops spam listings).
    MAX_SHOPS_ADDED_PER_CUSTOMER: int = 5

    # mock: no SMS is sent and the OTP is always OTP_MOCK_CODE (local only).
    # sns: real SMS through AWS SNS.
    SMS_PROVIDER: Literal["mock", "sns"] = "mock"
    OTP_MOCK_CODE: str = "123456"
    AWS_REGION: str | None = None
    AWS_ACCESS_KEY_ID: str | None = None
    AWS_SECRET_ACCESS_KEY: str | None = None
    SNS_SENDER_ID: str | None = None

    @model_validator(mode="after")
    def _check(self):
        db = (self.DB_HOST, self.DB_PORT, self.DB_USER, self.DB_PASSWORD, self.DB_DATABASE)
        if not self.DATABASE_URL and None in db:
            raise ValueError("Set DB_HOST, DB_PORT, DB_USER, DB_PASSWORD and DB_DATABASE in .env")
        if len(self.SECRET_KEY) < 32:
            raise ValueError("SECRET_KEY must be at least 32 characters")
        # A fixed OTP anywhere but a laptop would let anyone log in as anyone.
        if self.SMS_PROVIDER == "mock" and self.ENV != "local":
            raise ValueError("SMS_PROVIDER=mock is only allowed when ENV=local")
        if self.SMS_PROVIDER == "sns" and not self.AWS_REGION:
            raise ValueError("SMS_PROVIDER=sns needs AWS_REGION")
        if self.SMS_PROVIDER == "mock" and len(self.OTP_MOCK_CODE) != self.OTP_LENGTH:
            raise ValueError("OTP_MOCK_CODE must be OTP_LENGTH digits")
        return self

    @property
    def sql(self) -> str:
        return self.DATABASE_URL or (
            f"postgresql+psycopg://{self.DB_USER}:{self.DB_PASSWORD}"
            f"@{self.DB_HOST}:{self.DB_PORT}/{self.DB_DATABASE}"
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()


cors_config = {
    "middleware_class": CORSMiddleware,
    "allow_origins": get_settings().CORS_ORIGINS,
    "allow_credentials": True,
    "allow_methods": ["*"],
    "allow_headers": ["*"],
}

db_config = {"pool_pre_ping": True} if get_settings().sql.startswith("postgresql") else {}
