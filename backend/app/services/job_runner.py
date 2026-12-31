"""Run long operations in the background, tracking progress on their job row."""

from __future__ import annotations

import logging
import uuid
from datetime import UTC, datetime
from typing import Any

from app.database import async_session_factory
from app.logging_config import redact_text
from app.models.job import Job
from app.scheduler.jobs import run_full_pipeline
from app.services.event_bus import Event, EventType, emit, publish

logger = logging.getLogger(__name__)


async def run_pipeline_job(job_id: uuid.UUID, asset_id: uuid.UUID, org_id: uuid.UUID, incremental: bool = False) -> Any:
    # Runs after the request has finished, so it needs its own session.
    async with async_session_factory() as session:
        job = await session.get(Job, job_id)
        if not job:
            return
        job.status = "running"
        job.started_at = datetime.now(UTC)
        job.progress_percent = 10
        emit(session, EventType.JOB_STARTED, "job", job_id, "Pipeline started", asset_id=str(asset_id))
        await session.commit()

        async def progress(percent: int, stage: str) -> None:
            # Announced directly: committing here would break the pipeline's single transaction.
            await publish(
                Event(
                    EventType.JOB_PROGRESS,
                    {
                        "resource_type": "job",
                        "resource_id": str(job_id),
                        "summary": stage,
                        "progress_percent": percent,
                    },
                )
            )

        try:
            result = await run_full_pipeline(
                str(asset_id), str(org_id), session, incremental=incremental, on_progress=progress
            )
            job.status = "completed"
            job.progress_percent = 100
            job.result = {**result, "asset_id": str(asset_id)}
            job.completed_at = datetime.now(UTC)
            await session.commit()
        except Exception as exc:
            logger.exception("Pipeline failed for job %s", job_id)
            await session.rollback()  # drop partial pipeline writes before recording the failure
            job = await session.get(Job, job_id)
            if job is None:
                return
            job.status = "failed"
            job.error_message = redact_text(str(exc))[:500]
            job.completed_at = datetime.now(UTC)
            emit(session, EventType.JOB_FAILED, "job", job_id, "Pipeline failed", asset_id=str(asset_id))
            await session.commit()
