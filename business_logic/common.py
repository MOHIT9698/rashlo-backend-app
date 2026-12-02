import functools
from typing import Any

from fastapi import Response
from sqlalchemy.exc import SQLAlchemyError

from business_logic.constants import Messages
from business_logic.exceptions import CustomException, ServerException


def customResponse(response: Response, msg: Messages, data: Any = None) -> dict:
    """The one success envelope every route returns: {status, msg, data}."""
    text, status, code = msg.value
    response.status_code = code
    body = {"status": status, "msg": text, "data": data}
    return {k: v for k, v in body.items() if v is not None}


def handled(route):
    """The route error ladder in one place: a database error rolls back and is a safe
    500, a ``CustomException`` passes through, anything else is a safe 500. The
    detail always goes to the log, never to the client."""

    @functools.wraps(route)
    def wrapper(*args, **kwargs):
        try:
            return route(*args, **kwargs)
        except SQLAlchemyError as e:
            if (db := kwargs.get("db")) is not None:
                db.rollback()
            raise ServerException(Messages.DATABASE_ERROR, error=e) from e
        except CustomException:
            raise
        except Exception as e:
            raise ServerException(Messages.SOMETHING_WENT_WRONG, error=e) from e

    return wrapper
