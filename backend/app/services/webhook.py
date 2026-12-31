"""Outbound webhook delivery with HMAC-SHA256 signatures."""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import logging

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.webhook import Webhook, WebhookDelivery
from app.services.event_bus import Event

logger = logging.getLogger(__name__)

RETRY_DELAYS = [1, 4, 16]


def _sign_payload(payload_bytes: bytes, secret: str) -> str:
    return "sha256=" + hmac.new(secret.encode(), payload_bytes, hashlib.sha256).hexdigest()


async def deliver_webhook(webhook: Webhook, event: Event, db: AsyncSession) -> bool:
    payload = {**event.to_dict(), "data": event.payload, "webhook_id": str(webhook.id)}
    payload_bytes = json.dumps(payload, default=str).encode()
    signature = _sign_payload(payload_bytes, webhook.secret)
    headers = {
        "Content-Type": "application/json",
        "X-Signature-256": signature,
        "X-DTS-Event": event.event_type.value,
    }

    success = False
    status_code = None
    error_msg: str | None = None
    attempts = 0

    async with httpx.AsyncClient(timeout=30) as client:
        for attempt, delay in enumerate(RETRY_DELAYS):
            attempts = attempt + 1
            try:
                resp = await client.post(webhook.url, content=payload_bytes, headers=headers)
                status_code = resp.status_code
                if resp.status_code < 300:
                    success = True
                    break
                error_msg = f"HTTP {resp.status_code}"
            except httpx.HTTPError as exc:
                error_msg = str(exc)
            if attempt < len(RETRY_DELAYS) - 1:
                await asyncio.sleep(delay)

    delivery = WebhookDelivery(
        webhook_id=webhook.id,
        event_type=event.event_type.value,
        status_code=status_code,
        success=success,
        attempts=attempts,
        request_body=payload,
        response_body=None,
        error=error_msg if not success else None,
    )
    db.add(delivery)
    return success


async def dispatch_webhooks(event: Event, db: AsyncSession) -> None:
    result = await db.execute(
        select(Webhook).where(
            Webhook.enabled.is_(True),
            Webhook.event_types.any(event.event_type.value),  # type: ignore[arg-type]  # ARRAY.any takes a value
        )
    )
    webhooks = list(result.scalars().all())
    for wh in webhooks:
        await deliver_webhook(wh, event, db)
    await db.flush()
