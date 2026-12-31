import uuid

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import cursor_params, get_session
from app.auth import require_permission
from app.models.alert import AlertChannel, AlertDelivery
from app.schemas.alert import AlertChannelCreate, AlertChannelResponse, AlertChannelUpdate, AlertDeliveryResponse
from app.schemas.common import CursorPage

router = APIRouter()


def _with_filter(configuration: dict, severity_filter: list[str] | None) -> dict:
    return configuration if severity_filter is None else {**configuration, "severity_filter": severity_filter}


@router.get("/channels", response_model=CursorPage[AlertChannelResponse])
async def list_alert_channels(
    user=require_permission("alert_channels", "r"),
    pagination: dict = Depends(cursor_params),
    db: AsyncSession = Depends(get_session),
):
    """List alert channels. Secrets are masked."""
    query = select(AlertChannel).where(AlertChannel.org_id == user.org_id).order_by(AlertChannel.created_at.desc())
    query = query.limit(pagination["limit"] + 1)
    result = await db.execute(query)
    items = list(result.scalars().all())

    has_more = len(items) > pagination["limit"]
    if has_more:
        items = items[: pagination["limit"]]

    return CursorPage(
        items=[AlertChannelResponse.model_validate(c) for c in items],
        next_cursor=str(items[-1].id) if has_more and items else None,
        has_more=has_more,
    )


@router.post("/channels", response_model=AlertChannelResponse, status_code=201)
async def create_alert_channel(
    body: AlertChannelCreate, _auth=require_permission("alert_channels", "c"), db: AsyncSession = Depends(get_session)
):
    """Create an email, Slack, Teams or PagerDuty channel."""
    channel = AlertChannel(
        org_id=_auth.org_id,
        name=body.name,
        channel_type=body.channel_type,
        configuration=_with_filter(body.configuration, body.severity_filter),
    )
    db.add(channel)
    await db.flush()
    await db.refresh(channel)
    return AlertChannelResponse.model_validate(channel)


@router.get("/channels/{channel_id}", response_model=AlertChannelResponse)
async def get_alert_channel(
    channel_id: uuid.UUID, user=require_permission("alert_channels", "r"), db: AsyncSession = Depends(get_session)
):
    """Get one alert channel."""
    channel = await db.get(AlertChannel, channel_id)
    if not channel:
        raise HTTPException(status_code=404, detail="Alert channel not found")
    return AlertChannelResponse.model_validate(channel)


@router.put("/channels/{channel_id}", response_model=AlertChannelResponse)
async def update_alert_channel(
    channel_id: uuid.UUID,
    body: AlertChannelUpdate,
    _auth=require_permission("alert_channels", "u"),
    db: AsyncSession = Depends(get_session),
):
    """Update an alert channel."""
    channel = await db.get(AlertChannel, channel_id)
    if not channel:
        raise HTTPException(status_code=404, detail="Alert channel not found")

    changes = body.model_dump(exclude_unset=True)
    severity_filter = changes.pop("severity_filter", None)
    if "configuration" in changes or severity_filter is not None:
        current = channel.configuration or {}
        incoming = changes.get("configuration")
        if incoming is None:
            incoming = current
        # Secrets are returned masked; sending the mask back keeps the stored value.
        incoming = {k: current.get(k) if v == "***" else v for k, v in incoming.items()}
        changes["configuration"] = _with_filter(incoming, severity_filter)
    for field, value in changes.items():
        setattr(channel, field, value)

    await db.flush()
    await db.refresh(channel)
    return AlertChannelResponse.model_validate(channel)


@router.delete("/channels/{channel_id}", status_code=204)
async def delete_alert_channel(
    channel_id: uuid.UUID, _auth=require_permission("alert_channels", "d"), db: AsyncSession = Depends(get_session)
):
    """Delete a channel and its delivery log."""
    channel = await db.get(AlertChannel, channel_id)
    if not channel:
        raise HTTPException(status_code=404, detail="Alert channel not found")
    # The delivery log belongs to the channel and goes with it.
    await db.execute(delete(AlertDelivery).where(AlertDelivery.channel_id == channel.id))
    await db.delete(channel)


@router.post("/channels/{channel_id}/test")
async def test_alert_channel(
    channel_id: uuid.UUID,
    db: AsyncSession = Depends(get_session),
    _auth=require_permission("alert_channels", "u"),
):
    """Send a test notification through the channel."""
    from app.services.alert_dispatcher import send_test_notification

    if await db.get(AlertChannel, channel_id) is None:
        raise HTTPException(status_code=404, detail="Alert channel not found")
    result = await send_test_notification(db, str(channel_id))
    if not result["success"]:
        raise HTTPException(status_code=502, detail=result.get("error", "Test notification failed"))
    return {"message": "Test notification sent successfully"}


@router.get("/deliveries", response_model=CursorPage[AlertDeliveryResponse])
async def list_alert_deliveries(
    user=require_permission("alert_channels", "r"),
    channel_id: uuid.UUID | None = Query(None),
    status: str | None = Query(None),
    pagination: dict = Depends(cursor_params),
    db: AsyncSession = Depends(get_session),
):
    """Delivery history: sent, failed, suppressed or digested."""
    query = select(AlertDelivery).order_by(AlertDelivery.created_at.desc())
    if channel_id:
        query = query.where(AlertDelivery.channel_id == channel_id)
    if status:
        query = query.where(AlertDelivery.status == status)

    query = query.limit(pagination["limit"] + 1)
    result = await db.execute(query)
    items = list(result.scalars().all())

    has_more = len(items) > pagination["limit"]
    if has_more:
        items = items[: pagination["limit"]]

    return CursorPage(
        items=[AlertDeliveryResponse.model_validate(d) for d in items],
        next_cursor=str(items[-1].id) if has_more and items else None,
        has_more=has_more,
    )
