import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_session
from app.auth import require_permission
from app.models.asset import Asset
from app.schemas.trust_score import TrustScoreHistoryPoint, TrustScoreHistoryResponse, TrustScoreResponse
from app.services import metrics_store
from app.services.cache import get_or_set
from app.services.validation import compute_trust

router = APIRouter()


async def build_trust_score(db: AsyncSession, asset: Asset) -> TrustScoreResponse:
    trust = await compute_trust(db, asset)
    return TrustScoreResponse(
        asset_id=asset.id,
        overall_score=trust["overall"],
        health_status=trust["status"],
        dimensions=[{"dimension": d["name"], "score": d["score"], "weight": d["weight"]} for d in trust["dimensions"]],
        computed_at=datetime.now(UTC),
    )


@router.get("/{asset_id}", response_model=TrustScoreResponse)
async def get_trust_score(
    asset_id: uuid.UUID,
    user=require_permission("assets", "r"),
    db: AsyncSession = Depends(get_session),
):
    """Current trust score with its per-dimension breakdown."""

    async def build() -> TrustScoreResponse:
        asset = await db.get(Asset, asset_id)
        if not asset:
            raise HTTPException(status_code=404, detail="Asset not found")
        return await build_trust_score(db, asset)

    return await get_or_set("trust_scores", str(asset_id), build)


@router.get("/{asset_id}/history", response_model=TrustScoreHistoryResponse)
async def get_trust_score_history(
    asset_id: uuid.UUID,
    user=require_permission("assets", "r"),
    days: int = Query(30, ge=1, le=365),
    db: AsyncSession = Depends(get_session),
):
    """Recorded trust scores over time."""
    if not await db.get(Asset, asset_id):
        raise HTTPException(status_code=404, detail="Asset not found")

    points = await metrics_store.history(db, asset_id, "trust_score", days=days)
    return TrustScoreHistoryResponse(
        asset_id=asset_id,
        history=[TrustScoreHistoryPoint(score=value, measured_at=at) for at, value in points],
    )
