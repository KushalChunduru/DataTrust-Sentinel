"""Trust Score computation using 6 DAMA-DMBOK dimensions.

Dimensions: Accuracy, Completeness, Consistency, Timeliness, Validity, Uniqueness.
Score range: 0-100.
Health status: >= 85 Healthy (green), >= 70 Warning (yellow), < 70 Critical (red).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime


@dataclass
class DimensionWeight:
    dimension: str
    weight: float
    score: float = 0.0


DEFAULT_WEIGHTS: dict[str, float] = {
    "accuracy": 0.20,
    "completeness": 0.20,
    "consistency": 0.15,
    "timeliness": 0.15,
    "validity": 0.15,
    "uniqueness": 0.15,
}


def compute_trust_score(
    metrics: dict[str, float],
    weights: dict[str, float] | None = None,
) -> dict:
    """Compute a 0-100 trust score from dimension metrics.

    Args:
        metrics: dimension name -> score (0-100) for each available dimension.
        weights: optional custom weights per dimension. Defaults to equal-ish split.

    Returns:
        dict with overall_score, health_status, dimensions list, computed_at.
    """
    w = weights or DEFAULT_WEIGHTS

    dimensions = []
    weighted_sum = 0.0
    total_weight = 0.0

    for dim, default_weight in w.items():
        score = metrics.get(dim, 0.0)
        score = max(0.0, min(100.0, score))
        weighted_sum += score * default_weight
        total_weight += default_weight
        dimensions.append(
            {
                "dimension": dim,
                "score": round(score, 2),
                "weight": default_weight,
            }
        )

    overall = round(weighted_sum / max(total_weight, 0.001), 2)
    health = _health_status(overall)

    return {
        "overall_score": overall,
        "health_status": health,
        "dimensions": dimensions,
        "computed_at": datetime.now(UTC).isoformat(),
    }


def compute_completeness(null_pct: float) -> float:
    return max(0.0, 100.0 - null_pct)


def compute_uniqueness(duplicate_pct: float) -> float:
    return max(0.0, 100.0 - duplicate_pct)


def compute_validity(invalid_pct: float) -> float:
    return max(0.0, 100.0 - invalid_pct)


def compute_timeliness(hours_since_update: float, sla_hours: float = 24.0) -> float:
    if hours_since_update <= sla_hours:
        return 100.0
    ratio = hours_since_update / sla_hours
    return max(0.0, 100.0 - (ratio - 1) * 50)


def compute_consistency(rule_pass_rate: float) -> float:
    return max(0.0, min(100.0, rule_pass_rate))


def compute_accuracy(error_rate: float) -> float:
    return max(0.0, 100.0 - error_rate * 100)


def _health_status(score: float) -> str:
    if score >= 85:
        return "healthy"
    if score >= 70:
        return "warning"
    return "critical"
