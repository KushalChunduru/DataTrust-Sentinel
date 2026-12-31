import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import cursor_params, get_session
from app.auth import require_permission
from app.models.monitor import Monitor
from app.schemas.common import CursorPage, RequestModel
from app.schemas.monitor import MonitorResponse

router = APIRouter()


class ScheduledJobCreate(RequestModel):
    name: str = Field(max_length=255)
    asset_id: uuid.UUID
    job_type: str = Field(max_length=30)
    cron_expression: str = Field(max_length=100)
    configuration: dict = Field(default_factory=dict)


class ScheduledJobResponse(BaseModel):
    id: uuid.UUID
    name: str
    asset_id: uuid.UUID
    job_type: str
    cron_expression: str
    configuration: dict
    enabled: bool
    last_run_at: datetime | None
    next_run_at: datetime | None
    created_at: datetime


@router.get("/jobs", response_model=CursorPage[MonitorResponse])
async def list_scheduled_jobs(
    user=require_permission("scheduler", "r"),
    pagination: dict = Depends(cursor_params),
    db: AsyncSession = Depends(get_session),
):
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


@router.post("/jobs", response_model=MonitorResponse, status_code=201)
async def create_scheduled_job(body: ScheduledJobCreate, _auth=require_permission("scheduler", "c"), db: AsyncSession = Depends(get_session)):
    monitor = Monitor(
        org_id=_auth.org_id,
        name=body.name,
        asset_id=body.asset_id,
        cron_expression=body.cron_expression,
        monitor_type=body.job_type,
        configuration=body.configuration,
    )
    db.add(monitor)
    await db.flush()
    await db.refresh(monitor)
    return MonitorResponse.model_validate(monitor)


@router.post("/jobs/{job_id}/trigger", status_code=202)
async def trigger_manual_run(
    job_id: uuid.UUID,
    _auth=require_permission("scheduler", "u"),
    db: AsyncSession = Depends(get_session),
):
    monitor = await db.get(Monitor, job_id)
    if not monitor:
        raise HTTPException(status_code=404, detail="Scheduled job not found")

    monitor.last_run_at = datetime.now(timezone.utc)
    await db.flush()
    return {"message": "Job triggered", "job_id": str(job_id)}


@router.delete("/jobs/{job_id}", status_code=204)
async def delete_scheduled_job(job_id: uuid.UUID, _auth=require_permission("scheduler", "d"), db: AsyncSession = Depends(get_session)):
    monitor = await db.get(Monitor, job_id)
    if not monitor:
        raise HTTPException(status_code=404, detail="Scheduled job not found")
    await db.delete(monitor)
