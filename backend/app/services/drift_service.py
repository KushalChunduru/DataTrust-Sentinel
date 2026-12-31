"""Persist drift results as metrics and anomalies."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ml.drift import AssetDriftReport, DriftSeverity, drift_to_metrics
from app.ml.mlflow_tracking import log_drift
from app.models.anomaly import Anomaly
from app.models.asset import Asset, Column
from app.services import metrics_store
from app.services.event_bus import EventType, emit


async def record_drift(db: AsyncSession, org_id: uuid.UUID, asset: Asset, report: AssetDriftReport) -> int:
    """Write every statistic to the metric time series and flag significant drift.

    One anomaly is kept open per drifting column. Returns the number created.
    """
    result = await db.execute(select(Column.name, Column.id).where(Column.asset_id == asset.id))
    column_ids = {row[0]: row[1] for row in result.all()}
    now = datetime.now(UTC)

    for metric in drift_to_metrics(report):
        await metrics_store.record(
            db, asset.id, metric["metric_name"], metric["value"], column_ids.get(metric["column_name"]), now
        )

    log_drift(str(asset.id), drift_to_metrics(report))

    created = 0
    for column in report.columns:
        if column.overall_severity != DriftSeverity.SIGNIFICANT:
            continue
        metric_name = f"drift_{column.column_name}"[:100]
        existing = await db.execute(
            select(Anomaly.id).where(
                Anomaly.asset_id == asset.id, Anomaly.metric_name == metric_name, Anomaly.status == "open"
            )
        )
        if existing.first():
            continue
        worst = next(r for r in column.results if r.severity == DriftSeverity.SIGNIFICANT)
        db.add(
            Anomaly(
                org_id=org_id,
                asset_id=asset.id,
                column_id=column_ids.get(column.column_name),
                metric_name=metric_name,
                severity="critical"
                if any(r.test_name == "psi" and r.statistic >= 0.5 for r in column.results)
                else "high",
                status="open",
                actual_value=worst.statistic,
                description=(
                    f"Significant distribution drift in column '{column.column_name}' "
                    f"({worst.test_name} = {worst.statistic:.4f})"
                ),
            )
        )
        created += 1
    if created:
        emit(
            db,
            EventType.DRIFT_DETECTED,
            "asset",
            asset.id,
            f"Significant drift in {created} column(s) of {asset.name}",
            severity="high",
        )
    return created
