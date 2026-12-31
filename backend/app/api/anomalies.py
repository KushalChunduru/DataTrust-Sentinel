import uuid

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import cursor_params, get_default_org_id, get_session
from app.models.anomaly import Anomaly
from app.schemas.anomaly import AnomalyAcknowledge, AnomalyResponse
from app.schemas.common import CursorPage

router = APIRouter()


@router.get("", response_model=CursorPage[AnomalyResponse])
async def list_anomalies(
    asset_id: uuid.UUID | None = Query(None),
    severity: str | None = Query(None),
    status: str | None = Query(None),
    pagination: dict = Depends(cursor_params),
    db: AsyncSession = Depends(get_session),
):
    org_id = get_default_org_id()
    query = select(Anomaly).where(Anomaly.org_id == org_id).order_by(Anomaly.detected_at.desc())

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


@router.get("/{anomaly_id}", response_model=AnomalyResponse)
async def get_anomaly(anomaly_id: uuid.UUID, db: AsyncSession = Depends(get_session)):
    anomaly = await db.get(Anomaly, anomaly_id)
    if not anomaly:
        raise HTTPException(status_code=404, detail="Anomaly not found")
    return AnomalyResponse.model_validate(anomaly)


@router.patch("/{anomaly_id}/acknowledge", response_model=AnomalyResponse)
async def acknowledge_anomaly(
    anomaly_id: uuid.UUID,
    body: AnomalyAcknowledge,
    db: AsyncSession = Depends(get_session),
):
    anomaly = await db.get(Anomaly, anomaly_id)
    if not anomaly:
        raise HTTPException(status_code=404, detail="Anomaly not found")

    anomaly.status = body.status
    await db.flush()
    await db.refresh(anomaly)
    return AnomalyResponse.model_validate(anomaly)
