"""Webhook Pydantic schemas."""

import ipaddress
import uuid
from datetime import datetime
from typing import Annotated
from urllib.parse import urlsplit

from pydantic import AfterValidator, Field, StringConstraints

from app.schemas.common import ORMBase, RequestModel


def _safe_url(value: str) -> str:
    """Only HTTP(S), and never a link-local address such as a cloud metadata service."""
    parts = urlsplit(value)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise ValueError("URL must be http or https")
    try:
        address = ipaddress.ip_address(parts.hostname)
    except ValueError:
        return value
    if address.is_link_local:
        raise ValueError("URL must not point to a link-local address")
    return value


WebhookUrl = Annotated[str, Field(max_length=2048), AfterValidator(_safe_url)]


class WebhookCreate(RequestModel):
    url: WebhookUrl
    event_types: list[str]
    # Used byte for byte to sign deliveries, so it is not trimmed.
    secret: Annotated[str, StringConstraints(strip_whitespace=False, max_length=255)]


class WebhookUpdate(RequestModel):
    url: WebhookUrl | None = None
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
