import uuid

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import cursor_params, get_default_org_id, get_session
from app.models.alert import AlertChannel, AlertDelivery
from app.schemas.alert import AlertChannelCreate, AlertChannelResponse, AlertChannelUpdate, AlertDeliveryResponse
from app.schemas.common import CursorPage

router = APIRouter()


@router.get("/channels", response_model=CursorPage[AlertChannelResponse])
async def list_alert_channels(
    pagination: dict = Depends(cursor_params),
    db: AsyncSession = Depends(get_session),
):
    org_id = get_default_org_id()
    query = select(AlertChannel).where(AlertChannel.org_id == org_id).order_by(AlertChannel.created_at.desc())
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
async def create_alert_channel(body: AlertChannelCreate, db: AsyncSession = Depends(get_session)):
    org_id = get_default_org_id()
    channel = AlertChannel(
        org_id=org_id,
        name=body.name,
        channel_type=body.channel_type,
        configuration=body.configuration,
    )
    db.add(channel)
    await db.flush()
    await db.refresh(channel)
    return AlertChannelResponse.model_validate(channel)


@router.get("/channels/{channel_id}", response_model=AlertChannelResponse)
async def get_alert_channel(channel_id: uuid.UUID, db: AsyncSession = Depends(get_session)):
    channel = await db.get(AlertChannel, channel_id)
    if not channel:
        raise HTTPException(status_code=404, detail="Alert channel not found")
    return AlertChannelResponse.model_validate(channel)


@router.put("/channels/{channel_id}", response_model=AlertChannelResponse)
async def update_alert_channel(
    channel_id: uuid.UUID,
    body: AlertChannelUpdate,
    db: AsyncSession = Depends(get_session),
):
    channel = await db.get(AlertChannel, channel_id)
    if not channel:
        raise HTTPException(status_code=404, detail="Alert channel not found")

    for field, value in body.model_dump(exclude_unset=True).items():
        setattr(channel, field, value)

    await db.flush()
    await db.refresh(channel)
    return AlertChannelResponse.model_validate(channel)


@router.delete("/channels/{channel_id}", status_code=204)
async def delete_alert_channel(channel_id: uuid.UUID, db: AsyncSession = Depends(get_session)):
    channel = await db.get(AlertChannel, channel_id)
    if not channel:
        raise HTTPException(status_code=404, detail="Alert channel not found")
    await db.delete(channel)


@router.get("/deliveries", response_model=CursorPage[AlertDeliveryResponse])
async def list_alert_deliveries(
    channel_id: uuid.UUID | None = Query(None),
    status: str | None = Query(None),
    pagination: dict = Depends(cursor_params),
    db: AsyncSession = Depends(get_session),
):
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
