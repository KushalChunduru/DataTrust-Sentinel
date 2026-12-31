import uuid

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import cursor_params, get_session
from app.auth import require_permission
from app.ml.feedback import get_model_performance, record_feedback
from app.models.anomaly import Anomaly
from app.schemas.anomaly import AnomalyAcknowledge, AnomalyDetailResponse, AnomalyResponse, RelatedSchemaChange
from app.schemas.common import CursorPage
from app.services.anomaly_service import related_schema_changes

router = APIRouter()
ml_router = APIRouter()  # also served at /api/v1/ml


@router.get("/ml/performance")
@ml_router.get("/performance")
async def ml_performance(
    asset_id: uuid.UUID | None = Query(None),
    _auth=require_permission("anomalies", "r"),
    db: AsyncSession = Depends(get_session),
):
    """Detector precision and false positive rate from steward feedback."""
    return await get_model_performance(db, str(asset_id) if asset_id else None)


@router.get("", response_model=CursorPage[AnomalyResponse])
async def list_anomalies(
    user=require_permission("anomalies", "r"),
    asset_id: uuid.UUID | None = Query(None),
    severity: str | None = Query(None),
    status: str | None = Query(None),
    pagination: dict = Depends(cursor_params),
    db: AsyncSession = Depends(get_session),
):
    """List anomalies with filters."""
    query = select(Anomaly).where(Anomaly.org_id == user.org_id).order_by(Anomaly.detected_at.desc())

    if asset_id:
        query = query.where(Anomaly.asset_id == asset_id)
    if severity:
        query = query.where(Anomaly.severity == severity)
    if status:
        query = query.where(Anomaly.status == status)

    if pagination["cursor"]:
        try:
            cursor_id = uuid.UUID(pagination["cursor"])
            cursor_anomaly = await db.get(Anomaly, cursor_id)
            if cursor_anomaly:
                query = query.where(Anomaly.detected_at < cursor_anomaly.detected_at)
        except ValueError:
            pass

    query = query.limit(pagination["limit"] + 1)
    result = await db.execute(query)
    items = list(result.scalars().all())

    has_more = len(items) > pagination["limit"]
    if has_more:
        items = items[: pagination["limit"]]

    return CursorPage(
        items=[AnomalyResponse.model_validate(a) for a in items],
        next_cursor=str(items[-1].id) if has_more and items else None,
        has_more=has_more,
    )


@router.get("/{anomaly_id}", response_model=AnomalyDetailResponse)
async def get_anomaly(
    anomaly_id: uuid.UUID, user=require_permission("anomalies", "r"), db: AsyncSession = Depends(get_session)
):
    """Get an anomaly with recent schema changes on the asset and upstream of it."""
    anomaly = await db.get(Anomaly, anomaly_id)
    if not anomaly:
        raise HTTPException(status_code=404, detail="Anomaly not found")
    detail = AnomalyDetailResponse.model_validate(anomaly)
    detail.related_schema_changes = [
        RelatedSchemaChange.model_validate(change) for change in await related_schema_changes(db, anomaly)
    ]
    return detail


@router.patch("/{anomaly_id}/acknowledge", response_model=AnomalyResponse)
async def acknowledge_anomaly(
    anomaly_id: uuid.UUID,
    body: AnomalyAcknowledge,
    _auth=require_permission("anomalies", "u"),
    db: AsyncSession = Depends(get_session),
):
    """Acknowledge or resolve an anomaly, optionally labelling it a true (TP) or false (FP) positive."""
    anomaly = await db.get(Anomaly, anomaly_id)
    if not anomaly:
        raise HTTPException(status_code=404, detail="Anomaly not found")

    anomaly.status = body.status
    if body.label:
        await record_feedback(db, anomaly, body.label, _auth.id, body.comment)
    await db.flush()
    await db.refresh(anomaly)
    return AnomalyResponse.model_validate(anomaly)
