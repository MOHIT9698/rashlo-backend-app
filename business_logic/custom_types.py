from typing import Generic, TypeVar

from pydantic import BaseModel

T = TypeVar("T")


class CommonSchema(BaseModel, Generic[T]):
    status: bool
    msg: str | None = None
    data: T | None = None


def common_schema(cls: type) -> type:
    """``response_model`` for a route that returns ``customResponse(data=cls)``."""
    return CommonSchema[cls]


class MessageSchema(BaseModel):
    """``response_model`` for a route that returns ``customResponse`` without data."""

    status: bool
    msg: str
