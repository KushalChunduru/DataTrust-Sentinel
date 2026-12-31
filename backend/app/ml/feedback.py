"""ML anomaly feedback loop — tracks TP/FP rates and computes retune parameters."""

import logging
import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ml.mlflow_tracking import log_retune
from app.models.anomaly import Anomaly, AnomalyFeedback
from app.models.ml import ModelVersion
from app.services.anomaly_service import contamination_for, injected_recall

logger = logging.getLogger(__name__)


async def get_model_performance(db: AsyncSession, asset_id: str | None = None) -> dict[str, Any]:
    query = select(
        AnomalyFeedback.label,
        func.count(AnomalyFeedback.id).label("verdicts"),
    ).group_by(AnomalyFeedback.label)

    if asset_id:
        query = query.join(Anomaly, AnomalyFeedback.anomaly_id == Anomaly.id).where(Anomaly.asset_id == asset_id)

    result = await db.execute(query)
    counts = {row.label: row.verdicts for row in result.all()}

    tp = counts.get("TP", 0)
    fp = counts.get("FP", 0)
    total = tp + fp

    precision = tp / total if total > 0 else None
    fpr = fp / total if total > 0 else None

    per_asset = await _per_asset(db, asset_id)
    # Feedback only covers anomalies that were raised, so misses are measured with injected ones.
    targets = [asset_id] if asset_id else [a["asset_id"] for a in per_asset[:20]]
    measured = {str(t): await injected_recall(db, uuid.UUID(str(t))) for t in targets}
    for entry in per_asset:
        entry["recall"] = measured.get(entry["asset_id"], {}).get("recall")
    injected = sum(m["injected"] for m in measured.values())

    return {
        "per_asset": per_asset,
        "trend": await _trend(db, asset_id),
        "recall": round(sum(m["detected"] for m in measured.values()) / injected, 4) if injected else None,
        "true_positives": tp,
        "false_positives": fp,
        "total_feedback": total,
        "precision": round(precision, 4) if precision is not None else None,
        "false_positive_rate": round(fpr, 4) if fpr is not None else None,
        "needs_retune": should_retune(tp, fp),
    }


def _scores(tp: int, fp: int) -> dict[str, Any]:
    total = tp + fp
    return {
        "true_positives": tp,
        "false_positives": fp,
        "precision": round(tp / total, 4) if total else None,
        "false_positive_rate": round(fp / total, 4) if total else None,
    }


async def _grouped(db: AsyncSession, key: Any, asset_id: str | None) -> dict[Any, dict[str, int]]:
    query = (
        select(key.label("key"), AnomalyFeedback.label, func.count(AnomalyFeedback.id).label("verdicts"))
        .join(Anomaly, AnomalyFeedback.anomaly_id == Anomaly.id)
        .group_by(key, AnomalyFeedback.label)
    )
    if asset_id:
        query = query.where(Anomaly.asset_id == asset_id)
    groups: dict[Any, dict[str, int]] = {}
    for row in (await db.execute(query)).all():
        groups.setdefault(row.key, {})[row.label] = row.verdicts
    return groups


async def _per_asset(db: AsyncSession, asset_id: str | None) -> list[dict[str, Any]]:
    groups = await _grouped(db, Anomaly.asset_id, asset_id)
    return [{"asset_id": str(k), **_scores(v.get("TP", 0), v.get("FP", 0))} for k, v in groups.items()]


async def _trend(db: AsyncSession, asset_id: str | None) -> list[dict[str, Any]]:
    groups = await _grouped(db, func.date_trunc("week", AnomalyFeedback.created_at), asset_id)
    return [
        {"week": k.date().isoformat(), **_scores(v.get("TP", 0), v.get("FP", 0))} for k, v in sorted(groups.items())
    ]


async def record_feedback(
    db: AsyncSession, anomaly: Anomaly, label: str, user_id: uuid.UUID, comment: str | None = None
) -> None:
    """Store a TP/FP verdict (one per user and anomaly) and retune the asset's model when due."""
    existing = (
        await db.execute(
            select(AnomalyFeedback)
            .where(AnomalyFeedback.anomaly_id == anomaly.id, AnomalyFeedback.user_id == user_id)
            .limit(1)
        )
    ).scalar_one_or_none()
    if existing:
        existing.label, existing.comment = label, comment
    else:
        db.add(AnomalyFeedback(anomaly_id=anomaly.id, label=label, user_id=user_id, comment=comment))
    await db.flush()
    await _retune(db, anomaly)


async def _retune(db: AsyncSession, anomaly: Anomaly) -> None:
    """After every 50 verdicts on an asset, adjust its Isolation Forest contamination if quality is off."""
    counts = await _grouped(db, Anomaly.asset_id, str(anomaly.asset_id))
    verdicts = counts.get(anomaly.asset_id, {})
    tp, fp = verdicts.get("TP", 0), verdicts.get("FP", 0)
    if (tp + fp) % 50 or not should_retune(tp, fp):
        return
    current = await contamination_for(db, anomaly.asset_id)
    params = compute_retune_params(tp, fp, current)
    version = datetime.now(UTC).strftime("%Y%m%d%H%M%S%f")
    db.add(
        ModelVersion(
            org_id=anomaly.org_id,
            model_name=f"isolation_forest:{anomaly.asset_id}",
            version=version,
            algorithm="isolation_forest",
            hyperparameters={"contamination": params["new_contamination"]},
            metrics={
                "before_contamination": current,
                "precision": params["precision"],
                "false_positive_rate": params["fpr"],
                "feedback_count": params["feedback_count"],
            },
            stage="production",
        )
    )
    logger.info(
        "Retuned model for asset %s: contamination %s -> %s", anomaly.asset_id, current, params["new_contamination"]
    )
    log_retune(str(anomaly.asset_id), params)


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
