"""Webhook Pydantic schemas."""

import uuid
from datetime import datetime
from typing import Annotated

from pydantic import Field, StringConstraints

from app.schemas.common import ORMBase, RequestModel


class WebhookCreate(RequestModel):
    url: str = Field(max_length=2048)
    event_types: list[str]
    # Used byte for byte to sign deliveries, so it is not trimmed.
    secret: Annotated[str, StringConstraints(strip_whitespace=False, max_length=255)]


class WebhookUpdate(RequestModel):
    url: str | None = Field(None, max_length=2048)
    event_types: list[str] | None = None
    enabled: bool | None = None


class WebhookResponse(ORMBase):
    id: uuid.UUID
    org_id: uuid.UUID
    url: str
    event_types: list[str]
    enabled: bool
    created_at: datetime
    updated_at: datetime


class WebhookDeliveryResponse(ORMBase):
    id: uuid.UUID
    webhook_id: uuid.UUID
    event_type: str
    status_code: int | None
    success: bool
    attempts: int
    error: str | None
    created_at: datetime
