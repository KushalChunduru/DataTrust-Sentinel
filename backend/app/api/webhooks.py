"""Webhook registration and delivery endpoints."""

import uuid
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import cursor_params, get_session
from app.auth import require_permission
from app.models.user import User
from app.models.webhook import Webhook, WebhookDelivery
from app.schemas.common import CursorPage
from app.schemas.webhook import WebhookCreate, WebhookDeliveryResponse, WebhookResponse, WebhookUpdate

router = APIRouter()


@router.get("", response_model=CursorPage[WebhookResponse])
async def list_webhooks(
    pagination: dict = Depends(cursor_params),
    db: AsyncSession = Depends(get_session),
    _auth: User = require_permission("alert_channels", "r"),
) -> Any:
    """List webhooks."""
    org_id = _auth.org_id
    query = select(Webhook).where(Webhook.org_id == org_id).order_by(Webhook.created_at.desc())
    query = query.limit(pagination["limit"] + 1)
    result = await db.execute(query)
    items = list(result.scalars().all())
    has_more = len(items) > pagination["limit"]
    if has_more:
        items = items[: pagination["limit"]]
    return CursorPage(
        items=[WebhookResponse.model_validate(w) for w in items],
        next_cursor=str(items[-1].id) if has_more and items else None,
        has_more=has_more,
    )


@router.post("", response_model=WebhookResponse, status_code=201)
async def create_webhook(
    body: WebhookCreate,
    db: AsyncSession = Depends(get_session),
    _auth: User = require_permission("alert_channels", "c"),
) -> Any:
    """Register a signed outbound webhook."""
    org_id = _auth.org_id
    wh = Webhook(
        org_id=org_id,
        url=body.url,
        secret=body.secret,
        event_types=body.event_types,
    )
    db.add(wh)
    await db.flush()
    await db.refresh(wh)
    return WebhookResponse.model_validate(wh)


@router.get("/{webhook_id}", response_model=WebhookResponse)
async def get_webhook(
    webhook_id: uuid.UUID,
    db: AsyncSession = Depends(get_session),
    _auth: User = require_permission("alert_channels", "r"),
) -> Any:
    """Get one webhook."""
    wh = await db.get(Webhook, webhook_id)
    if not wh:
        raise HTTPException(status_code=404, detail="Webhook not found")
    return WebhookResponse.model_validate(wh)


@router.put("/{webhook_id}", response_model=WebhookResponse)
async def update_webhook(
    webhook_id: uuid.UUID,
    body: WebhookUpdate,
    db: AsyncSession = Depends(get_session),
    _auth: User = require_permission("alert_channels", "u"),
) -> Any:
    """Update a webhook."""
    wh = await db.get(Webhook, webhook_id)
    if not wh:
        raise HTTPException(status_code=404, detail="Webhook not found")
    for field, value in body.model_dump(exclude_unset=True).items():
        setattr(wh, field, value)
    await db.flush()
    await db.refresh(wh)
    return WebhookResponse.model_validate(wh)


@router.delete("/{webhook_id}", status_code=204)
async def delete_webhook(
    webhook_id: uuid.UUID,
    db: AsyncSession = Depends(get_session),
    _auth: User = require_permission("alert_channels", "d"),
) -> None:
    """Delete a webhook."""
    wh = await db.get(Webhook, webhook_id)
    if not wh:
        raise HTTPException(status_code=404, detail="Webhook not found")
    await db.delete(wh)


@router.get("/{webhook_id}/deliveries", response_model=CursorPage[WebhookDeliveryResponse])
async def list_webhook_deliveries(
    webhook_id: uuid.UUID,
    pagination: dict = Depends(cursor_params),
    db: AsyncSession = Depends(get_session),
    _auth: User = require_permission("alert_channels", "r"),
) -> Any:
    """Delivery log of a webhook."""
    query = (
        select(WebhookDelivery)
        .where(WebhookDelivery.webhook_id == webhook_id)
        .order_by(WebhookDelivery.created_at.desc())
        .limit(pagination["limit"] + 1)
    )
    result = await db.execute(query)
    items = list(result.scalars().all())
    has_more = len(items) > pagination["limit"]
    if has_more:
        items = items[: pagination["limit"]]
    return CursorPage(
        items=[WebhookDeliveryResponse.model_validate(d) for d in items],
        next_cursor=str(items[-1].id) if has_more and items else None,
        has_more=has_more,
    )
