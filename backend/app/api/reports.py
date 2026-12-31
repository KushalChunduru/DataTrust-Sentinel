import logging
import uuid
from datetime import UTC, datetime
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from fastapi.responses import FileResponse, HTMLResponse, Response
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_session
from app.auth import require_permission
from app.config import settings
from app.database import async_session_factory
from app.models.anomaly import Anomaly
from app.models.asset import Asset
from app.models.incident import Incident
from app.models.job import Job
from app.schemas.report import ReportRequest, ReportResponse
from app.services.data_access import recent_snapshots
from app.services.event_bus import EventType, emit
from app.services.report_generator import (
    build_report_data,
    generate_report_html,
    generate_report_json,
    generate_report_pdf,
)
from app.services.validation import compute_trust, latest_statuses

router = APIRouter()
logger = logging.getLogger(__name__)

MEDIA_TYPES = {"html": "text/html", "json": "application/json", "pdf": "application/pdf"}


def _report_dir() -> Path:
    path = Path(settings.UPLOAD_DIR) / "reports"
    path.mkdir(parents=True, exist_ok=True)
    return path


async def _report_data(db: AsyncSession, asset: Asset) -> dict:
    trust = await compute_trust(db, asset)
    statuses = [status for _, status in await latest_statuses(db, asset.id)]
    anomalies = {
        row[0]: row[1]
        for row in (
            (
                await db.execute(
                    select(Anomaly.status, func.count()).where(Anomaly.asset_id == asset.id).group_by(Anomaly.status)
                )
            ).all()
        )
    }
    incidents = {
        row[0]: row[1]
        for row in (
            (
                await db.execute(
                    select(Incident.status, func.count())
                    .where(Incident.linked_asset_ids.any(asset.id))  # type: ignore[arg-type]  # ARRAY.any takes a value
                    .group_by(Incident.status)
                )
            ).all()
        )
    }
    snapshots = await recent_snapshots(db, asset.id, 1)
    profile = snapshots[0].columns_json if snapshots else {}
    return build_report_data(
        asset_name=asset.name,
        trust_score={
            "overall_score": trust["overall"],
            "health_status": trust["status"],
            "dimensions": [
                {"dimension": d["name"], "score": d["score"], "weight": d["weight"]} for d in trust["dimensions"]
            ],
        },
        profiling_stats={"row_count": profile.get("row_count"), "column_count": profile.get("column_count")}
        if profile
        else None,
        validation_summary={"total": len(statuses), "passed": statuses.count("pass"), "failed": statuses.count("fail")},
        anomaly_summary={
            "total": sum(anomalies.values()),
            "open": anomalies.get("open", 0),
            "acknowledged": anomalies.get("acknowledged", 0),
            "resolved": anomalies.get("resolved", 0),
        },
        incident_summary={
            "total": sum(incidents.values()),
            "open": incidents.get("open", 0),
            "resolved": incidents.get("resolved", 0),
        },
    )


def _render(data: dict, fmt: str) -> bytes:
    if fmt == "pdf":
        return generate_report_pdf(data)
    if fmt == "json":
        return generate_report_json(data).encode()
    return generate_report_html(data).encode()


async def _write_report(job_id: uuid.UUID, asset_id: uuid.UUID, fmt: str) -> None:
    async with async_session_factory() as db:
        job = await db.get(Job, job_id)
        if job is None:
            return
        job.status, job.started_at = "running", datetime.now(UTC)
        try:
            asset = await db.get(Asset, asset_id)
            if asset is None:
                raise LookupError("Asset no longer exists")
            content = _render(await _report_data(db, asset), fmt)
            # Without the PDF library the generator returns HTML; name the file for what it holds.
            if fmt == "pdf" and not content.startswith(b"%PDF"):
                fmt = "html"
            name = f"{job_id}.{fmt}"
            (_report_dir() / name).write_bytes(content)
            job.status, job.progress_percent = "completed", 100
            job.result = {**(job.result or {}), "file": name}
        except Exception:
            logger.exception("Report generation failed for job %s", job_id)
            job.status, job.error_message = "failed", "Report generation failed"
            emit(db, EventType.JOB_FAILED, "job", job_id, "Report generation failed")
        job.completed_at = datetime.now(UTC)
        await db.commit()


@router.post("/generate", response_model=ReportResponse, status_code=202)
async def generate_report(
    body: ReportRequest,
    background_tasks: BackgroundTasks,
    _auth=require_permission("reports", "c"),
    db: AsyncSession = Depends(get_session),
):
    """Start generating a report in the background."""
    asset = await db.get(Asset, body.asset_id)
    if not asset:
        raise HTTPException(status_code=404, detail="Asset not found")

    job = Job(
        org_id=_auth.org_id,
        job_type="report",
        status="queued",
        result={"asset_id": str(body.asset_id), "format": body.format, "report_type": body.report_type},
    )
    db.add(job)
    await db.commit()
    await db.refresh(job)
    background_tasks.add_task(_write_report, job.id, body.asset_id, body.format)

    return ReportResponse(
        id=job.id,
        asset_id=body.asset_id,
        report_type=body.report_type,
        format=body.format,
        status="queued",
        download_url=f"/api/v1/reports/{job.id}/download",
        created_at=job.created_at,
    )


@router.get("/{report_id}/download")
async def download_report(
    report_id: uuid.UUID,
    _auth=require_permission("reports", "r"),
    db: AsyncSession = Depends(get_session),
):
    """Download a finished report."""
    job = await db.get(Job, report_id)
    if not job or job.job_type != "report" or job.org_id != _auth.org_id:
        raise HTTPException(status_code=404, detail="Report not found")
    name = (job.result or {}).get("file")
    if job.status != "completed" or not name or not (_report_dir() / name).is_file():
        raise HTTPException(status_code=409, detail=f"Report is not ready (status: {job.status})")
    return FileResponse(_report_dir() / name, media_type=MEDIA_TYPES[name.rsplit(".", 1)[1]], filename=name)


@router.get("/preview/{asset_id}")
async def preview_report(
    asset_id: uuid.UUID,
    user=require_permission("reports", "r"),
    format: str = Query("html", pattern="^(html|json|pdf)$"),
    db: AsyncSession = Depends(get_session),
):
    """HTML preview of an asset report."""
    asset = await db.get(Asset, asset_id)
    if not asset:
        raise HTTPException(status_code=404, detail="Asset not found")

    data = await _report_data(db, asset)
    if format == "pdf":
        return Response(content=generate_report_pdf(data), media_type="application/pdf")
    if format == "json":
        return Response(content=generate_report_json(data), media_type="application/json")
    return HTMLResponse(content=generate_report_html(data))
