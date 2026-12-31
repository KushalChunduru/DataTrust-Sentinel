"""Data Trust Score computation — DAMA-DMBOK dimensions."""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from enum import StrEnum


class HealthStatus(StrEnum):
    HEALTHY = "healthy"
    WARNING = "warning"
    CRITICAL = "critical"


DEFAULT_WEIGHTS = {
    "completeness": 0.20,
    "validity": 0.20,
    "uniqueness": 0.15,
    "timeliness": 0.15,
    "consistency": 0.15,
    "accuracy": 0.15,
}


@dataclass
class DimensionScore:
    name: str
    score: float
    weight: float
    weighted_score: float
    details: dict = field(default_factory=dict)


@dataclass
class TrustScore:
    overall: float
    status: HealthStatus
    dimensions: list[DimensionScore]
    level: str  # column, table, dataset, domain, org


def _clamp(value: float) -> float:
    return max(0.0, min(100.0, value))


def _health_status(score: float) -> HealthStatus:
    if score >= 85.0:
        return HealthStatus.HEALTHY
    if score >= 70.0:
        return HealthStatus.WARNING
    return HealthStatus.CRITICAL


def compute_completeness(null_count: int, total_rows: int) -> float:
    if total_rows == 0:
        return 100.0
    return _clamp((1.0 - null_count / total_rows) * 100.0)


def compute_validity(rules_passed: int, rules_total: int) -> float:
    if rules_total == 0:
        return 100.0
    return _clamp((rules_passed / rules_total) * 100.0)


def compute_uniqueness(duplicate_count: int, total_rows: int) -> float:
    if total_rows == 0:
        return 100.0
    return _clamp((1.0 - duplicate_count / total_rows) * 100.0)


def compute_timeliness(
    hours_since_update: float,
    expected_frequency_hours: float = 24.0,
    decay_rate: float = 0.5,
) -> float:
    """Exponential decay: score drops as data ages beyond expected frequency."""
    if hours_since_update <= expected_frequency_hours:
        return 100.0
    overdue = hours_since_update - expected_frequency_hours
    decay = math.exp(-decay_rate * overdue / expected_frequency_hours)
    return _clamp(decay * 100.0)


def compute_consistency(consistent_checks: int, total_checks: int) -> float:
    if total_checks == 0:
        return 100.0
    return _clamp((consistent_checks / total_checks) * 100.0)


def compute_accuracy(anomaly_free_points: int, total_points: int) -> float:
    if total_points == 0:
        return 100.0
    return _clamp((anomaly_free_points / total_points) * 100.0)


def calculate_trust_score(
    null_count: int = 0,
    total_rows: int = 0,
    rules_passed: int = 0,
    rules_total: int = 0,
    duplicate_count: int = 0,
    hours_since_update: float = 0.0,
    expected_frequency_hours: float = 24.0,
    consistent_checks: int = 0,
    total_checks: int = 0,
    anomaly_free_points: int = 0,
    total_anomaly_points: int = 0,
    weights: dict[str, float] | None = None,
    level: str = "table",
) -> TrustScore:
    """Compute composite trust score from DAMA-DMBOK dimensions."""
    w = weights or DEFAULT_WEIGHTS.copy()
    total_weight = sum(w.values())
    if total_weight == 0:
        total_weight = 1.0

    scores_raw = {
        "completeness": compute_completeness(null_count, total_rows),
        "validity": compute_validity(rules_passed, rules_total),
        "uniqueness": compute_uniqueness(duplicate_count, total_rows),
        "timeliness": compute_timeliness(hours_since_update, expected_frequency_hours),
        "consistency": compute_consistency(consistent_checks, total_checks),
        "accuracy": compute_accuracy(anomaly_free_points, total_anomaly_points),
    }

    dimensions = []
    overall = 0.0
    for dim_name, raw in scores_raw.items():
        weight = w.get(dim_name, 0.0)
        weighted = raw * weight / total_weight
        overall += weighted
        dimensions.append(
            DimensionScore(
                name=dim_name,
                score=round(raw, 2),
                weight=weight,
                weighted_score=round(weighted, 2),
            )
        )

    overall = round(_clamp(overall), 2)
    return TrustScore(
        overall=overall,
        status=_health_status(overall),
        dimensions=dimensions,
        level=level,
    )


def aggregate_trust_scores(
    scores: list[TrustScore],
    level: str,
    weights: list[float] | None = None,
) -> TrustScore:
    """Aggregate multiple trust scores (e.g. column -> table, table -> dataset)."""
    if not scores:
        return TrustScore(overall=0.0, status=HealthStatus.CRITICAL, dimensions=[], level=level)
    if weights is None:
        weights = [1.0] * len(scores)
    total_weight = sum(weights)
    if total_weight == 0:
        total_weight = 1.0

    overall = sum(s.overall * w for s, w in zip(scores, weights, strict=False)) / total_weight

    dim_names = [d.name for d in scores[0].dimensions] if scores[0].dimensions else []
    agg_dims = []
    for dim_name in dim_names:
        dim_scores = []
        for s in scores:
            for d in s.dimensions:
                if d.name == dim_name:
                    dim_scores.append(d.score)
                    break
        avg = sum(dim_scores) / len(dim_scores) if dim_scores else 0.0
        agg_dims.append(
            DimensionScore(
                name=dim_name,
                score=round(avg, 2),
                weight=scores[0].dimensions[0].weight if scores[0].dimensions else 0.0,
                weighted_score=0.0,
            )
        )

    overall = round(_clamp(overall), 2)
    return TrustScore(
        overall=overall,
        status=_health_status(overall),
        dimensions=agg_dims,
        level=level,
    )
