import asyncio
import logging
import time
from datetime import UTC, datetime

from fastapi import APIRouter, Request, Response
from sqlalchemy import text

from app.database import async_session_factory
from app.scheduler.scheduler import scheduler

router = APIRouter()
logger = logging.getLogger(__name__)

VERSION = "0.1.0"
_start_time = time.monotonic()


@router.get("/health")
async def health():
    """Liveness probe: the process is up."""
    return {
        "status": "ok",
        "timestamp": datetime.now(UTC).isoformat(),
        "service": "datatrust-sentinel-api",
        "version": VERSION,
    }


async def _check_db() -> None:
    async with async_session_factory() as session:
        await session.execute(text("SELECT 1"))


@router.get("/health/ready")
async def readiness(request: Request, response: Response):
    """Readiness probe covering the database, Redis and the scheduler. Reports shutting_down while draining."""
    checks = {}

    # This endpoint is public: log failures, but do not return connection details to the caller.
    try:
        await asyncio.wait_for(_check_db(), timeout=3)
        checks["db"] = "ok"
    except Exception:
        logger.exception("Database readiness check failed")
        checks["db"] = "error"

    try:
        await asyncio.wait_for(request.app.state.redis.ping(), timeout=3)
        checks["redis"] = "ok"
    except Exception:
        checks["redis"] = "error"

    checks["scheduler"] = "ok" if scheduler.running else "not_running"

    if getattr(request.app.state, "shutting_down", False):
        response.status_code = 503
        return {
            "status": "shutting_down",
            "checks": checks,
            "version": VERSION,
            "uptime_seconds": round(time.monotonic() - _start_time, 1),
        }

    if checks["db"] != "ok":
        status = "unhealthy"
        response.status_code = 503
    elif all(value == "ok" for value in checks.values()):
        status = "healthy"
    else:
        status = "degraded"

    return {
        "status": status,
        "checks": checks,
        "version": VERSION,
        "uptime_seconds": round(time.monotonic() - _start_time, 1),
    }
