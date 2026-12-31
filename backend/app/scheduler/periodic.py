"""Recurring jobs: SLA checks, alert digests and due monitors."""

from __future__ import annotations

import logging
import uuid
from datetime import UTC, datetime

from apscheduler.triggers.cron import CronTrigger
from sqlalchemy import select

from app.database import async_session_factory
from app.models.job import Job
from app.models.monitor import Monitor
from app.scheduler.scheduler import scheduler
from app.services.alert_dispatcher import flush_digests
from app.services.data_contracts import check_all_contracts
from app.services.job_runner import run_pipeline_job
from app.services.redis_client import get_redis

logger = logging.getLogger(__name__)


async def _claim(name: str, seconds: int) -> bool:
    """Every worker runs a scheduler; only the one that gets the lock runs the job."""
    try:
        return bool(await get_redis().set(f"dts:lock:{name}", "1", nx=True, ex=seconds))
    except Exception:
        return True  # without Redis there is nothing to coordinate through


async def sla_job() -> None:
    if await _claim("sla", 14 * 60):
        async with async_session_factory() as db:
            await check_all_contracts(db)


async def digest_job() -> None:
    if await _claim("digest", 55 * 60):
        async with async_session_factory() as db:
            await flush_digests(db)
            await db.commit()


def is_due(cron: str, last_run: datetime, now: datetime) -> bool:
    try:
        next_run = CronTrigger.from_crontab(cron, timezone=UTC).get_next_fire_time(None, last_run)
    except ValueError:
        return False
    return next_run is not None and next_run <= now


async def monitor_job() -> None:
    if not await _claim("monitors", 55):
        return
    now = datetime.now(UTC)
    runs: list[tuple[uuid.UUID, uuid.UUID, uuid.UUID]] = []
    async with async_session_factory() as db:
        monitors = (await db.execute(select(Monitor).where(Monitor.enabled.is_(True)))).scalars().all()
        for monitor in monitors:
            if not monitor.asset_id or not is_due(
                monitor.cron_expression, monitor.last_run_at or monitor.created_at, now
            ):
                continue
            job = Job(
                org_id=monitor.org_id, job_type="profile", status="queued", result={"asset_id": str(monitor.asset_id)}
            )
            db.add(job)
            await db.flush()
            monitor.last_run_at = now
            runs.append((job.id, monitor.asset_id, monitor.org_id))
        await db.commit()
    for job_id, asset_id, org_id in runs:
        await run_pipeline_job(job_id, asset_id, org_id)


def register_periodic_jobs() -> None:
    for job, minutes in ((sla_job, 15), (digest_job, 60), (monitor_job, 1)):
        scheduler.add_job(job, "interval", minutes=minutes, id=job.__name__, replace_existing=True)
