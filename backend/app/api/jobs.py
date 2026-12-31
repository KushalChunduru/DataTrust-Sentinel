"""Progress of background jobs."""

import uuid
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_session
from app.auth import require_permission
from app.models.job import Job
from app.models.user import User
from app.schemas.job import JobStatusResponse

router = APIRouter()


@router.get("/{job_id}/status", response_model=JobStatusResponse)
async def get_job_status(
    job_id: uuid.UUID,
    _auth: User = require_permission("assets", "r"),
    db: AsyncSession = Depends(get_session),
) -> Any:
    """Status and progress of a background job."""
    job = await db.get(Job, job_id)
    if not job or job.org_id != _auth.org_id:
        raise HTTPException(status_code=404, detail="Job not found")
    return JobStatusResponse(
        job_id=job.id,
        job_type=job.job_type,
        status=job.status,
        progress_pct=job.progress_percent,
        started_at=job.started_at,
        completed_at=job.completed_at,
        error_message=job.error_message,
    )
