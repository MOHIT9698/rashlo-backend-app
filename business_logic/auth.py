from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from auth.models import User, UserType
from business_logic.constants import Messages
from business_logic.exceptions import CustomException, TokenExpired
from business_logic.security import ACCESS, decode_token
from database import get_db

_bearer = HTTPBearer(auto_error=False)


def get_verified_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
    db: Session = Depends(get_db),
) -> User:
    """Every protected route depends on this: a valid access token for an active user."""
    if credentials is None:
        raise CustomException(Messages.TOKEN_NOT_PROVIDED)
    user = db.get(User, decode_token(credentials.credentials, ACCESS))
    if user is None:
        raise TokenExpired()
    if not user.is_active:
        raise CustomException(Messages.ACCOUNT_INACTIVE)
    return user


def get_customer(user: User = Depends(get_verified_user)) -> User:
    """A verified user whose account is a customer account."""
    if user.user_type != UserType.CUSTOMER.value:
        raise CustomException(Messages.CUSTOMERS_ONLY)
    return user


def get_store_user(user: User = Depends(get_verified_user)) -> User:
    """A verified user whose account is a store account."""
    if user.user_type != UserType.STORE.value:
        raise CustomException(Messages.STORES_ONLY)
    return user
