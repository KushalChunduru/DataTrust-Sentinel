"""Read and write the metric time series."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.metric import MetricDefinition, MetricValue

# name -> (display name, unit, pillar)
DEFINITIONS = {
    "row_count": ("Row Count", "rows", "volume"),
    "null_rate": ("Null Rate", "percent", "quality"),
    "mean": ("Mean", None, "distribution"),
    "freshness_hours": ("Hours Since Update", "hours", "freshness"),
    "trust_score": ("Trust Score", "score", "quality"),
    "drift_psi": ("Population Stability Index", None, "distribution"),
    "drift_ks": ("Kolmogorov-Smirnov statistic", None, "distribution"),
    "drift_jsd": ("Jensen-Shannon distance", None, "distribution"),
    "drift_chi2": ("Chi-squared statistic", None, "distribution"),
}


async def definition_id(db: AsyncSession, name: str) -> uuid.UUID:
    query = select(MetricDefinition.id).where(MetricDefinition.name == name)
    found = (await db.execute(query)).scalar_one_or_none()
    if found:
        return found
    display, unit, pillar = DEFINITIONS.get(name, (name, None, "quality"))
    # Two workers may create the same definition at once.
    await db.execute(
        insert(MetricDefinition)
        .values(
            id=uuid.uuid4(),
            name=name,
            display_name=display,
            unit=unit,
            pillar=pillar,
            level="column" if name.startswith("drift_") or name == "mean" else "table",
            exact_or_approx="approx" if name.startswith("drift_") else "exact",
        )
        .on_conflict_do_nothing(index_elements=["name"])
    )
    return (await db.execute(query)).scalar_one()


async def record(
    db: AsyncSession,
    asset_id: uuid.UUID,
    name: str,
    value: float,
    column_id: uuid.UUID | None = None,
    at: datetime | None = None,
) -> None:
    db.add(
        MetricValue(
            asset_id=asset_id,
            column_id=column_id,
            metric_def_id=await definition_id(db, name),
            value=float(value),
            measured_at=at or datetime.now(UTC),
        )
    )


async def history(
    db: AsyncSession, asset_id: uuid.UUID, name: str, column_id: uuid.UUID | None = None, days: int = 90
) -> list[tuple[datetime, float]]:
    """Oldest first."""
    result = await db.execute(
        select(MetricValue.measured_at, MetricValue.value)
        .join(MetricDefinition, MetricDefinition.id == MetricValue.metric_def_id)
        .where(
            MetricValue.asset_id == asset_id,
            MetricDefinition.name == name,
            MetricValue.column_id == column_id if column_id else MetricValue.column_id.is_(None),
            MetricValue.measured_at >= datetime.now(UTC) - timedelta(days=days),
        )
        .order_by(MetricValue.measured_at)
    )
    return [(row.measured_at, row.value) for row in result.all()]
