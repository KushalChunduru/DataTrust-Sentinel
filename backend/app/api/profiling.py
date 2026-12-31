import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_session
from app.auth import require_permission
from app.models.asset import Asset
from app.models.job import Job
from app.schemas.job import JobResponse

router = APIRouter()


async def _execute_pipeline(job_id: uuid.UUID, asset_id: uuid.UUID, org_id: uuid.UUID, db_url: str) -> None:
    import logging

    from sqlalchemy.ext.asyncio import AsyncSession as AS, create_async_engine
    from sqlalchemy.orm import sessionmaker

    from app.scheduler.jobs import run_full_pipeline

    logger = logging.getLogger(__name__)
    engine = create_async_engine(db_url, echo=False)
    async_session = sessionmaker(engine, class_=AS, expire_on_commit=False)

    async with async_session() as session:
        job = await session.get(Job, job_id)
        if not job:
            return

        job.status = "running"
        job.started_at = datetime.now(timezone.utc)
        job.progress_percent = 10
        await session.commit()

        try:
            result = await run_full_pipeline(str(asset_id), str(org_id), session)
            job.status = "completed"
            job.progress_percent = 100
            job.result = result
            job.completed_at = datetime.now(timezone.utc)
        except Exception as e:
            logger.error("Pipeline failed for job %s: %s", job_id, e)
            await session.rollback()  # drop partial pipeline writes before recording the failure
            job = await session.get(Job, job_id)
            job.status = "failed"
            job.error_message = str(e)
            job.completed_at = datetime.now(timezone.utc)

        await session.commit()

    await engine.dispose()


@router.post("/runs", response_model=JobResponse, status_code=202)
async def trigger_profiling(
    asset_id: uuid.UUID,
    background_tasks: BackgroundTasks,
    _auth=require_permission("sources", "c"),
    db: AsyncSession = Depends(get_session),
):
    asset = await db.get(Asset, asset_id)
    if not asset:
        raise HTTPException(status_code=404, detail="Asset not found")

    job = Job(
        org_id=_auth.org_id,
        job_type="profile",
        status="queued",
    )
    db.add(job)
    await db.flush()
    await db.refresh(job)
    await db.commit()  # the background task reads the job in its own session

    from app.config import settings
    background_tasks.add_task(_execute_pipeline, job.id, asset_id, _auth.org_id, settings.DATABASE_URL)

    return JobResponse.model_validate(job)


@router.get("/runs", response_model=list[JobResponse])
async def list_profiling_runs(
    user=require_permission("sources", "r"),
    asset_id: uuid.UUID | None = None,
    db: AsyncSession = Depends(get_session),
):
    query = (
        select(Job)
        .where(Job.org_id == user.org_id, Job.job_type == "profile")
        .order_by(Job.created_at.desc())
        .limit(50)
    )
    result = await db.execute(query)
    return [JobResponse.model_validate(j) for j in result.scalars().all()]


@router.get("/runs/{job_id}", response_model=JobResponse)
async def get_profiling_run(
    job_id: uuid.UUID,
    user=require_permission("sources", "r"),
    db: AsyncSession = Depends(get_session),
):
    job = await db.get(Job, job_id)
    if not job or job.job_type != "profile":
        raise HTTPException(status_code=404, detail="Profiling run not found")
    return JobResponse.model_validate(job)


@router.post("/compare")
async def compare_profiling_runs(
    job_id_a: uuid.UUID,
    job_id_b: uuid.UUID,
    significance_threshold: float = 2.0,
    _auth=require_permission("sources", "r"),
    db: AsyncSession = Depends(get_session),
):
    from app.services.incremental_profiler import compare_profiles

    job_a = await db.get(Job, job_id_a)
    job_b = await db.get(Job, job_id_b)
    if not job_a or not job_b:
        raise HTTPException(status_code=404, detail="One or both profiling runs not found")

    profile_a = job_a.result or {}
    profile_b = job_b.result or {}

    diffs = await compare_profiles(profile_a, profile_b, significance_threshold)
    return {"job_id_a": str(job_id_a), "job_id_b": str(job_id_b), "diffs": diffs}
