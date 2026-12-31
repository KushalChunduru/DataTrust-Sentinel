import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import cursor_params, get_session
from app.auth import require_permission
from app.models.monitor import Monitor
from app.schemas.common import CursorPage
from app.schemas.monitor import MonitorCreate, MonitorResponse, MonitorUpdate

router = APIRouter()


@router.get("", response_model=CursorPage[MonitorResponse])
async def list_monitors(
    user=require_permission("scheduler", "r"),
    pagination: dict = Depends(cursor_params),
    db: AsyncSession = Depends(get_session),
):
    """List monitors."""
    query = select(Monitor).where(Monitor.org_id == user.org_id).order_by(Monitor.created_at.desc())
    query = query.limit(pagination["limit"] + 1)
    result = await db.execute(query)
    items = list(result.scalars().all())

    has_more = len(items) > pagination["limit"]
    if has_more:
        items = items[: pagination["limit"]]

    return CursorPage(
        items=[MonitorResponse.model_validate(m) for m in items],
        next_cursor=str(items[-1].id) if has_more and items else None,
        has_more=has_more,
    )


@router.post("", response_model=MonitorResponse, status_code=201)
async def create_monitor(
    body: MonitorCreate, _auth=require_permission("scheduler", "c"), db: AsyncSession = Depends(get_session)
):
    """Create a scheduled monitor for an asset."""
    monitor = Monitor(
        org_id=_auth.org_id,
        name=body.name,
        description=body.description,
        asset_id=body.asset_id,
        cron_expression=body.cron_expression,
        monitor_type=body.monitor_type,
        configuration=body.configuration,
        alert_channel_ids=body.alert_channel_ids,
    )
    db.add(monitor)
    await db.flush()
    await db.refresh(monitor)
    return MonitorResponse.model_validate(monitor)


@router.get("/{monitor_id}", response_model=MonitorResponse)
async def get_monitor(
    monitor_id: uuid.UUID, user=require_permission("scheduler", "r"), db: AsyncSession = Depends(get_session)
):
    """Get one monitor."""
    monitor = await db.get(Monitor, monitor_id)
    if not monitor:
        raise HTTPException(status_code=404, detail="Monitor not found")
    return MonitorResponse.model_validate(monitor)


@router.put("/{monitor_id}", response_model=MonitorResponse)
async def update_monitor(
    monitor_id: uuid.UUID,
    body: MonitorUpdate,
    _auth=require_permission("scheduler", "u"),
    db: AsyncSession = Depends(get_session),
):
    """Update a monitor."""
    monitor = await db.get(Monitor, monitor_id)
    if not monitor:
        raise HTTPException(status_code=404, detail="Monitor not found")

    for field, value in body.model_dump(exclude_unset=True).items():
        setattr(monitor, field, value)

    await db.flush()
    await db.refresh(monitor)
    return MonitorResponse.model_validate(monitor)


@router.delete("/{monitor_id}", status_code=204)
async def delete_monitor(
    monitor_id: uuid.UUID, _auth=require_permission("scheduler", "d"), db: AsyncSession = Depends(get_session)
):
    """Delete a monitor."""
    monitor = await db.get(Monitor, monitor_id)
    if not monitor:
        raise HTTPException(status_code=404, detail="Monitor not found")
    await db.delete(monitor)
