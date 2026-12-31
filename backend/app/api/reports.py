import uuid

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import HTMLResponse, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_session
from app.auth import require_permission
from app.models.asset import Asset
from app.models.job import Job
from app.schemas.report import ReportRequest, ReportResponse
from app.services.report_generator import build_report_data, generate_report_html, generate_report_json, generate_report_pdf

router = APIRouter()


@router.post("/generate", status_code=202)
async def generate_report(
    body: ReportRequest,
    _auth=require_permission("reports", "c"),
    db: AsyncSession = Depends(get_session),
):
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
    await db.flush()
    await db.refresh(job)

    return ReportResponse(
        id=job.id,
        asset_id=body.asset_id,
        report_type=body.report_type,
        format=body.format,
        status="queued",
        created_at=job.created_at,
    )


@router.get("/preview/{asset_id}")
async def preview_report(
    asset_id: uuid.UUID,
    user=require_permission("reports", "r"),
    format: str = "html",
    db: AsyncSession = Depends(get_session),
):
    asset = await db.get(Asset, asset_id)
    if not asset:
        raise HTTPException(status_code=404, detail="Asset not found")

    score = (asset.quality_score or 0.0) * 100
    trust_data = {
        "overall_score": score,
        "health_status": "healthy" if score >= 85 else "warning" if score >= 70 else "critical",
        "dimensions": [
            {"dimension": d, "score": score, "weight": w}
            for d, w in [
                ("accuracy", 0.20), ("completeness", 0.20), ("consistency", 0.15),
                ("timeliness", 0.15), ("validity", 0.15), ("uniqueness", 0.15),
            ]
        ],
    }

    data = build_report_data(
        asset_name=asset.name,
        trust_score=trust_data,
    )

    if format == "pdf":
        pdf_bytes = generate_report_pdf(data)
        return Response(content=pdf_bytes, media_type="application/pdf")
    elif format == "json":
        return Response(content=generate_report_json(data), media_type="application/json")
    else:
        return HTMLResponse(content=generate_report_html(data))
