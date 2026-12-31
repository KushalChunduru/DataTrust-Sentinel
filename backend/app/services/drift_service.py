"""Persist drift results as metrics and anomalies."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ml.drift import AssetDriftReport, DriftSeverity, drift_to_metrics
from app.models.anomaly import Anomaly
from app.models.asset import Asset, Column
from app.models.metric import MetricDefinition, MetricValue

DISPLAY_NAMES = {
    "drift_psi": "Population Stability Index",
    "drift_ks": "Kolmogorov-Smirnov statistic",
    "drift_jsd": "Jensen-Shannon distance",
    "drift_chi2": "Chi-squared statistic",
}


async def _metric_definition(db: AsyncSession, name: str) -> MetricDefinition:
    result = await db.execute(select(MetricDefinition).where(MetricDefinition.name == name))
    definition = result.scalars().first()
    if definition is None:
        definition = MetricDefinition(
            name=name,
            display_name=DISPLAY_NAMES.get(name, name),
            pillar="distribution",
            level="column",
            exact_or_approx="approx",
        )
        db.add(definition)
        await db.flush()
    return definition


async def record_drift(db: AsyncSession, org_id: uuid.UUID, asset: Asset, report: AssetDriftReport) -> int:
    """Write every statistic to the metric time series and flag significant drift.

    One anomaly is kept open per drifting column. Returns the number created.
    """
    result = await db.execute(select(Column.name, Column.id).where(Column.asset_id == asset.id))
    column_ids = dict(result.all())
    now = datetime.now(timezone.utc)

    for metric in drift_to_metrics(report):
        definition = await _metric_definition(db, metric["metric_name"])
        db.add(MetricValue(
            asset_id=asset.id,
            column_id=column_ids.get(metric["column_name"]),
            metric_def_id=definition.id,
            value=metric["value"],
            measured_at=now,
        ))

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
        db.add(Anomaly(
            org_id=org_id,
            asset_id=asset.id,
            column_id=column_ids.get(column.column_name),
            metric_name=metric_name,
            severity="high",
            status="open",
            actual_value=worst.statistic,
            description=(
                f"Significant distribution drift in column '{column.column_name}' "
                f"({worst.test_name} = {worst.statistic:.4f})"
            ),
        ))
        created += 1
    return created
