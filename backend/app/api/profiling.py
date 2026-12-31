import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_default_org_id, get_session
from app.models.asset import Asset
from app.models.job import Job
from app.schemas.job import JobResponse

router = APIRouter()


async def _execute_pipeline(job_id: uuid.UUID, asset_id: uuid.UUID, org_id: uuid.UUID, db_url: str) -> None:
    """Execute profiling pipeline in background."""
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
            job.status = "failed"
            job.error_message = str(e)
            job.completed_at = datetime.now(timezone.utc)

        await session.commit()

    await engine.dispose()


@router.post("/runs", response_model=JobResponse, status_code=202)
async def trigger_profiling(
    asset_id: uuid.UUID,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_session),
):
    asset = await db.get(Asset, asset_id)
    if not asset:
        raise HTTPException(status_code=404, detail="Asset not found")

    org_id = get_default_org_id()
    job = Job(
        org_id=org_id,
        job_type="profile",
        status="queued",
    )
    db.add(job)
    await db.flush()
    await db.refresh(job)

    from app.config import settings
    background_tasks.add_task(_execute_pipeline, job.id, asset_id, org_id, settings.DATABASE_URL)

    return JobResponse.model_validate(job)


@router.get("/runs", response_model=list[JobResponse])
async def list_profiling_runs(
    asset_id: uuid.UUID | None = None,
    db: AsyncSession = Depends(get_session),
):
    org_id = get_default_org_id()
    query = (
        select(Job)
        .where(Job.org_id == org_id, Job.job_type == "profile")
        .order_by(Job.created_at.desc())
        .limit(50)
    )
    result = await db.execute(query)
    return [JobResponse.model_validate(j) for j in result.scalars().all()]


@router.get("/runs/{job_id}", response_model=JobResponse)
async def get_profiling_run(
    job_id: uuid.UUID,
    db: AsyncSession = Depends(get_session),
):
    job = await db.get(Job, job_id)
    if not job or job.job_type != "profile":
        raise HTTPException(status_code=404, detail="Profiling run not found")
    return JobResponse.model_validate(job)
