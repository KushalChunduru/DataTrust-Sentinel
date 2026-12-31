import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_session
from app.auth import require_permission
from app.models.asset import Asset
from app.schemas.trust_score import TrustScoreHistoryPoint, TrustScoreHistoryResponse, TrustScoreResponse
from app.services.trust_score import compute_trust_score

router = APIRouter()


@router.get("/{asset_id}", response_model=TrustScoreResponse)
async def get_trust_score(
    asset_id: uuid.UUID,
    user=require_permission("assets", "r"),
    db: AsyncSession = Depends(get_session),
):
    asset = await db.get(Asset, asset_id)
    if not asset:
        raise HTTPException(status_code=404, detail="Asset not found")

    quality = asset.quality_score or 0.0
    score_pct = quality * 100

    metrics = {
        "accuracy": score_pct,
        "completeness": score_pct,
        "consistency": score_pct,
        "timeliness": score_pct,
        "validity": score_pct,
        "uniqueness": score_pct,
    }

    result = compute_trust_score(metrics)
    return TrustScoreResponse(
        asset_id=asset_id,
        overall_score=result["overall_score"],
        health_status=result["health_status"],
        dimensions=result["dimensions"],
        computed_at=datetime.now(timezone.utc),
    )


@router.get("/{asset_id}/history", response_model=TrustScoreHistoryResponse)
async def get_trust_score_history(
    asset_id: uuid.UUID,
    user=require_permission("assets", "r"),
    days: int = Query(30, ge=1, le=365),
    db: AsyncSession = Depends(get_session),
):
    asset = await db.get(Asset, asset_id)
    if not asset:
        raise HTTPException(status_code=404, detail="Asset not found")

    score = (asset.quality_score or 0.0) * 100
    return TrustScoreHistoryResponse(
        asset_id=asset_id,
        history=[
            TrustScoreHistoryPoint(
                score=score,
                measured_at=datetime.now(timezone.utc),
            )
        ],
    )
