import uuid

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_session
from app.auth import require_permission
from app.models.asset import Asset, SchemaSnapshot
from app.models.job import Job
from app.schemas.job import JobResponse
from app.services.data_access import recent_snapshots
from app.services.job_runner import run_pipeline_job
from app.services.profile_comparator import compare_profiles

router = APIRouter()


@router.post("/runs", response_model=JobResponse, status_code=202)
async def trigger_profiling(
    asset_id: uuid.UUID,
    background_tasks: BackgroundTasks,
    mode: str = Query("full", pattern="^(full|incremental)$"),
    _auth=require_permission("sources", "c"),
    db: AsyncSession = Depends(get_session),
):
    """Run the pipeline for an asset: profile, schema and drift checks, validation, detection and trust score."""
    asset = await db.get(Asset, asset_id)
    if not asset:
        raise HTTPException(status_code=404, detail="Asset not found")

    job = Job(
        org_id=_auth.org_id,
        job_type="profile",
        status="queued",
        result={"asset_id": str(asset_id)},
    )
    db.add(job)
    await db.flush()
    await db.refresh(job)
    await db.commit()  # the background task reads the job in its own session

    background_tasks.add_task(run_pipeline_job, job.id, asset_id, _auth.org_id, mode == "incremental")

    return JobResponse.model_validate(job)


@router.get("/runs", response_model=list[JobResponse])
async def list_profiling_runs(
    user=require_permission("sources", "r"),
    asset_id: uuid.UUID | None = None,
    db: AsyncSession = Depends(get_session),
):
    """List profiling runs."""
    query = (
        select(Job)
        .where(Job.org_id == user.org_id, Job.job_type == "profile")
        .order_by(Job.created_at.desc())
        .limit(50)
    )
    if asset_id:
        query = query.where(Job.result["asset_id"].astext == str(asset_id))
    result = await db.execute(query)
    return [JobResponse.model_validate(j) for j in result.scalars().all()]


@router.get("/runs/{job_id}", response_model=JobResponse)
async def get_profiling_run(
    job_id: uuid.UUID,
    user=require_permission("sources", "r"),
    db: AsyncSession = Depends(get_session),
):
    """Get one profiling run."""
    job = await db.get(Job, job_id)
    if not job or job.job_type != "profile":
        raise HTTPException(status_code=404, detail="Profiling run not found")
    return JobResponse.model_validate(job)


async def _compare(db: AsyncSession, run_a: uuid.UUID, run_b: uuid.UUID, sigmas: float) -> dict:
    """``run_a`` and ``run_b`` are profiling job ids or snapshot ids of one asset."""
    profiles, asset_ids = [], []
    for run_id in (run_a, run_b):
        snapshot = await db.get(SchemaSnapshot, run_id)
        if snapshot:
            profiles.append(snapshot.columns_json)
            asset_ids.append(str(snapshot.asset_id))
            continue
        job = await db.get(Job, run_id)
        if not job or job.job_type != "profile" or not (job.result or {}).get("profile"):
            raise HTTPException(status_code=404, detail=f"Profiling run {run_id} not found")
        result = job.result or {}
        profiles.append(result["profile"])
        asset_ids.append(str(result.get("asset_id")))
    if asset_ids[0] != asset_ids[1]:
        raise HTTPException(status_code=422, detail="Both runs must belong to the same asset")

    history = []
    if asset_ids[0]:
        history = [
            s.columns_json
            for s in await recent_snapshots(db, uuid.UUID(asset_ids[0]), 30)
            if isinstance(s.columns_json.get("columns"), list)
        ]
    diffs = compare_profiles(profiles[0], profiles[1], history, sigmas)
    return {"run_a": str(run_a), "run_b": str(run_b), "diffs": diffs}


@router.get("/compare")
async def compare_runs(
    run_a: uuid.UUID,
    run_b: uuid.UUID,
    sigmas: float = Query(2.0, gt=0),
    _auth=require_permission("sources", "r"),
    db: AsyncSession = Depends(get_session),
):
    """Compare two profiling runs of the same asset, column by column."""
    return await _compare(db, run_a, run_b, sigmas)


@router.post("/compare")
async def compare_profiling_runs(
    job_id_a: uuid.UUID,
    job_id_b: uuid.UUID,
    significance_threshold: float = Query(2.0, gt=0),
    _auth=require_permission("sources", "r"),
    db: AsyncSession = Depends(get_session),
):
    """Compare two profiling runs given in the request body."""
    result = await _compare(db, job_id_a, job_id_b, significance_threshold)
    return {"job_id_a": str(job_id_a), "job_id_b": str(job_id_b), "diffs": result["diffs"]}
