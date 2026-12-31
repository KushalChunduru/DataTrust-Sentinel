"""Record each profile's metrics and flag the ones that break with their own history."""

from __future__ import annotations

import logging
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import numpy as np
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.metrics import anomaly_detected_total
from app.ml.detector import AnomalyDetector
from app.ml.models.statistical import Severity
from app.models.anomaly import Anomaly
from app.models.asset import Asset, Column
from app.models.lineage import LineageEdge
from app.models.metric import MetricDefinition, MetricValue
from app.models.ml import ModelVersion
from app.models.schema_change import SchemaChangeEvent
from app.services import metrics_store
from app.services.event_bus import EventType, emit

logger = logging.getLogger(__name__)

MIN_HISTORY = 10


async def contamination_for(db: AsyncSession, asset_id: uuid.UUID) -> float:
    """The value set by the last retraining of this asset's model, or the default."""
    result = await db.execute(
        select(ModelVersion.hyperparameters)
        .where(ModelVersion.model_name == f"isolation_forest:{asset_id}")
        .order_by(ModelVersion.created_at.desc())
        .limit(1)
    )
    params = result.scalar_one_or_none() or {}
    return float(params.get("contamination", settings.ANOMALY_DETECTION_CONTAMINATION))


def _series_from(profile: dict[str, Any]) -> list[tuple[str, str | None, float]]:
    """(metric name, column name, value) for everything tracked over time."""
    columns = profile.get("columns", [])
    rows = profile.get("row_count", 0)
    cells = rows * len(columns)
    values: list[tuple[str, str | None, float]] = [("row_count", None, rows)]
    if cells:
        values.append(("null_rate", None, sum(c.get("null_count", 0) for c in columns) / cells * 100))
    for column in columns:
        values.append(("null_rate", column["column_name"], column.get("null_pct", 0.0)))
        if column.get("mean") is not None:
            values.append(("mean", column["column_name"], column["mean"]))
    return values


async def detect_for_asset(
    db: AsyncSession, org_id: uuid.UUID, asset: Asset, profile: dict[str, Any]
) -> dict[str, Any]:
    """Compare this profile with past ones, open anomalies for outliers and extend the history."""
    result = await db.execute(select(Column.name, Column.id).where(Column.asset_id == asset.id))
    column_ids = {row[0]: row[1] for row in result.all()}
    detector = AnomalyDetector(contamination=await contamination_for(db, asset.id))
    now = datetime.now(UTC)
    created: list[Anomaly] = []
    checked = 0

    for name, column, value in _series_from(profile):
        column_id = column_ids.get(column) if column else None
        if column and column_id is None:
            continue
        past = [v for _, v in await metrics_store.history(db, asset.id, name, column_id)]
        await metrics_store.record(db, asset.id, name, value, column_id, now)
        if len(past) < MIN_HISTORY:
            continue
        checked += 1
        series = np.array([*past, value], dtype=np.float64)
        label = f"{column}_{name}" if column else name
        try:
            run = detector.detect({label: series})
        except Exception:
            logger.warning("Anomaly detection failed for %s", label, exc_info=True)
            continue
        flagged = any(r.labels and r.labels[-1] == Severity.CRITICAL for r in run.results.values())
        if not flagged:
            continue
        existing = await db.execute(
            select(Anomaly.id).where(
                Anomaly.asset_id == asset.id, Anomaly.metric_name == label[:100], Anomaly.status == "open"
            )
        )
        if existing.first():
            continue
        mean, std = float(np.mean(past)), float(np.std(past))
        sigma = round(abs(value - mean) / std, 2) if std else None
        anomaly = Anomaly(
            org_id=org_id,
            asset_id=asset.id,
            column_id=column_id,
            metric_name=label[:100],
            severity="critical" if sigma is None or sigma >= 5 else "high",
            status="open",
            expected_value=round(mean, 4),
            actual_value=float(value),
            deviation_sigma=sigma,
            description=f"{label} of {asset.name} is {value:g}; recent average is {mean:g}",
        )
        db.add(anomaly)
        created.append(anomaly)

    await db.flush()
    for anomaly in created:
        anomaly_detected_total.labels(anomaly.severity, asset.asset_type).inc()
        emit(
            db,
            EventType.ANOMALY_DETECTED,
            "anomaly",
            anomaly.id,
            anomaly.description or "",
            severity=anomaly.severity,
            asset_id=str(asset.id),
            asset_name=asset.name,
        )
    return {"metrics_checked": checked, "anomalies_found": len(created), "anomaly_ids": [str(a.id) for a in created]}


async def related_schema_changes(db: AsyncSession, anomaly: Anomaly) -> list[SchemaChangeEvent]:
    """Schema changes on the asset or anything upstream in the week before the anomaly."""
    seen = {anomaly.asset_id}
    frontier = [anomaly.asset_id]
    while frontier:
        parents = await db.execute(select(LineageEdge.source_asset_id).where(LineageEdge.target_asset_id.in_(frontier)))
        frontier = [i for i in set(parents.scalars().all()) if i not in seen]
        seen.update(frontier)
    result = await db.execute(
        select(SchemaChangeEvent)
        .where(
            SchemaChangeEvent.asset_id.in_(seen),
            SchemaChangeEvent.detected_at >= anomaly.detected_at - timedelta(days=7),
            SchemaChangeEvent.detected_at <= anomaly.detected_at + timedelta(hours=1),
        )
        .order_by(SchemaChangeEvent.detected_at.desc())
        .limit(20)
    )
    return list(result.scalars().all())


async def injected_recall(db: AsyncSession, asset_id: uuid.UUID) -> dict[str, Any]:
    """Share of artificial spikes the detector catches when added to the asset's own metric history."""
    series = await db.execute(
        select(MetricDefinition.name, MetricValue.column_id)
        .join(MetricDefinition, MetricDefinition.id == MetricValue.metric_def_id)
        .where(MetricValue.asset_id == asset_id, MetricDefinition.name.in_(["row_count", "null_rate", "mean"]))
        .distinct()
        .limit(20)
    )
    detector = AnomalyDetector(contamination=await contamination_for(db, asset_id))
    injected = detected = 0
    for name, column_id in series.all():
        past = [v for _, v in await metrics_store.history(db, asset_id, name, column_id)]
        if len(past) < MIN_HISTORY:
            continue
        mean, std = float(np.mean(past)), float(np.std(past))
        spike = mean + 6 * std if std else mean * 2 + 1
        run = detector.detect({name: np.array([*past, spike], dtype=np.float64)})
        injected += 1
        detected += any(r.labels and r.labels[-1] == Severity.CRITICAL for r in run.results.values())
    return {"injected": injected, "detected": detected, "recall": round(detected / injected, 4) if injected else None}
