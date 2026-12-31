import uuid
from typing import Generic, TypeVar

from pydantic import BaseModel, ConfigDict

T = TypeVar("T")


class CursorPage(BaseModel, Generic[T]):
    items: list[T]
    next_cursor: str | None = None
    has_more: bool = False


class RFC7807Error(BaseModel):
    type: str = "about:blank"
    title: str
    status: int
    detail: str | None = None
    instance: str | None = None


class RequestModel(BaseModel):
    """Base for request bodies: trims surrounding whitespace and caps the length of every string field."""

    model_config = ConfigDict(str_strip_whitespace=True, str_max_length=10_000)


class IdResponse(BaseModel):
    id: uuid.UUID


class MessageResponse(BaseModel):
    message: str


class ORMBase(BaseModel):
    model_config = ConfigDict(from_attributes=True)
