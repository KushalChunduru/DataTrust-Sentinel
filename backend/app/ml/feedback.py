"""ML anomaly feedback loop — tracks TP/FP rates and computes retune parameters."""

import logging
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.anomaly import Anomaly, AnomalyFeedback

logger = logging.getLogger(__name__)


async def get_model_performance(
    db: AsyncSession, asset_id: str | None = None
) -> dict[str, Any]:
    query = select(
        AnomalyFeedback.label,
        func.count(AnomalyFeedback.id).label("count"),
    ).group_by(AnomalyFeedback.label)

    if asset_id:
        query = query.join(Anomaly, AnomalyFeedback.anomaly_id == Anomaly.id).where(
            Anomaly.asset_id == asset_id
        )

    result = await db.execute(query)
    counts = {row.label: row.count for row in result.all()}

    tp = counts.get("TP", 0)
    fp = counts.get("FP", 0)
    total = tp + fp

    precision = tp / total if total > 0 else None
    fpr = fp / total if total > 0 else None

    return {
        "true_positives": tp,
        "false_positives": fp,
        "total_feedback": total,
        "precision": round(precision, 4) if precision is not None else None,
        "false_positive_rate": round(fpr, 4) if fpr is not None else None,
        "needs_retune": should_retune(tp, fp),
    }


def should_retune(tp: int, fp: int) -> bool:
    total = tp + fp
    if total < 50:
        return False
    fpr = fp / total
    precision = tp / total
    return fpr > 0.15 or precision < 0.85


def compute_retune_params(tp: int, fp: int, current_contamination: float = 0.1) -> dict[str, Any]:
    total = tp + fp
    if total < 50:
        return {"retune_needed": False, "contamination": current_contamination}

    fpr = fp / total
    precision = tp / total

    new_contamination = current_contamination
    if fpr > 0.15:
        new_contamination = max(0.01, current_contamination * 0.8)
    elif precision < 0.85:
        new_contamination = min(0.5, current_contamination * 1.2)

    return {
        "retune_needed": True,
        "current_contamination": current_contamination,
        "new_contamination": round(new_contamination, 4),
        "fpr": round(fpr, 4),
        "precision": round(precision, 4),
        "feedback_count": total,
    }
