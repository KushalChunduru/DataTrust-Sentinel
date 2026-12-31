"""Scheduled job definitions.

Pipeline: profile → schema_check → drift_check → validate → detect → trust_score.
"""

from __future__ import annotations

import logging
import time
import uuid
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.metrics import profiling_job_duration_seconds
from app.ml.drift import detect_drift_from_profiles, drift_report_to_dict
from app.models.asset import Asset, SchemaSnapshot
from app.models.rule import Rule
from app.services import data_access
from app.services.anomaly_service import detect_for_asset
from app.services.drift_service import record_drift
from app.services.event_bus import EventType, emit
from app.services.schema_tracker import compute_schema_hash, detect_schema_changes, record_schema_changes
from app.services.validation import run_rules, update_trust_score

logger = logging.getLogger(__name__)


async def run_profiling_job(
    asset_id: str,
    org_id: str,
    db: AsyncSession | None = None,
    previous: dict | None = None,
    incremental: bool = False,
) -> dict:
    """Run statistical profiling on a dataset and return profile results."""
    logger.info("Running profiling job for asset %s", asset_id)

    if db is not None:
        asset = await db.get(Asset, uuid.UUID(asset_id))
        if asset:
            result = await data_access.profile_asset(db, asset, previous, incremental)
            if result is not None:
                logger.info(
                    "Profiled %d rows, %d columns for asset %s", result["row_count"], result["column_count"], asset_id
                )
                return result

    logger.info("No local data available for asset %s, returning empty profile", asset_id)
    return {"row_count": 0, "column_count": 0, "columns": [], "profiled_at": datetime.now(UTC).isoformat()}


async def run_schema_check(
    asset_id: str,
    org_id: str,
    current_profile: dict,
    previous_profile: dict | None = None,
    db: AsyncSession | None = None,
) -> dict:
    """Detect schema changes between profiling runs."""
    logger.info("Running schema check for asset %s", asset_id)

    current_columns = current_profile.get("columns", [])
    if not current_columns:
        return {"has_changes": False, "changes": [], "schema_hash": ""}

    if not previous_profile or not previous_profile.get("columns"):
        return {
            "has_changes": False,
            "changes": [],
            "schema_hash": compute_schema_hash(current_columns),
            "note": "first profiling run, no previous schema to compare",
        }

    previous_columns = previous_profile["columns"]
    report = detect_schema_changes(previous_columns, current_columns, compute_schema_hash(previous_columns))

    downstream: list[uuid.UUID] = []
    if report.has_changes and db is not None:
        asset = await db.get(Asset, uuid.UUID(asset_id))
        if asset is not None:
            downstream = await record_schema_changes(db, uuid.UUID(org_id), asset, report)

    return {
        "has_changes": report.has_changes,
        "schema_hash": report.schema_hash,
        "breaking": report.breaking_count,
        "non_breaking": report.non_breaking_count,
        "downstream_flagged": [str(a) for a in downstream],
        "changes": [
            {
                "type": c.change_type,
                "column": c.column_name,
                "previous": c.previous_value,
                "current": c.current_value,
                "severity": c.severity,
            }
            for c in report.changes
        ],
    }


async def run_drift_check(
    asset_id: str,
    org_id: str,
    current_profile: dict,
    reference_profile: dict | None = None,
    db: AsyncSession | None = None,
) -> dict:
    """Detect distribution drift between reference and current profiles."""
    logger.info("Running drift check for asset %s", asset_id)

    if not reference_profile or not reference_profile.get("columns") or not current_profile.get("columns"):
        return {"has_drift": False, "columns": [], "note": "no reference profile available"}

    report = detect_drift_from_profiles(reference_profile, current_profile)
    if db is not None:
        asset = await db.get(Asset, uuid.UUID(asset_id))
        if asset is not None:
            await record_drift(db, uuid.UUID(org_id), asset, report)

    return drift_report_to_dict(report)


async def run_validation_job(
    asset_id: str,
    org_id: str,
    profile_result: dict | None = None,
    db: AsyncSession | None = None,
    previous_columns: list[dict] | None = None,
) -> dict:
    """Run the asset's enabled rules through the rule engine and store the results."""
    logger.info("Running validation job for asset %s", asset_id)
    empty = {"total_rules": 0, "passed": 0, "failed": 0, "error": 0}
    if db is None:
        return empty

    asset = await db.get(Asset, uuid.UUID(asset_id))
    result = await db.execute(select(Rule).where(Rule.asset_id == uuid.UUID(asset_id), Rule.enabled.is_(True)))
    rules = list(result.scalars().all())
    if asset is None or not rules:
        return empty

    run, _ = await run_rules(db, uuid.UUID(org_id), asset, rules, profile_result, previous_columns)
    return {"total_rules": run.total_rules, "passed": run.passed, "failed": run.failed, "error": run.error}


async def _drift_reference(db: AsyncSession, asset: Asset) -> dict | None:
    """The profile distributions are compared with, per the DRIFT_REFERENCE setting."""
    query = select(SchemaSnapshot.columns_json).where(SchemaSnapshot.asset_id == asset.id)
    if settings.DRIFT_REFERENCE == "previous":
        query = query.order_by(SchemaSnapshot.captured_at.desc())
    else:
        if settings.DRIFT_REFERENCE == "rolling30":
            query = query.where(SchemaSnapshot.captured_at >= datetime.now(UTC) - timedelta(days=30))
        query = query.order_by(SchemaSnapshot.captured_at)
    for profile in (await db.execute(query)).scalars():
        # Snapshots written by a source scan hold names and types only.
        if isinstance(profile, dict) and isinstance(profile.get("columns"), list):
            return profile
    return None


async def run_full_pipeline(
    asset_id: str,
    org_id: str,
    db: AsyncSession,
    reference_profile: dict | None = None,
    incremental: bool = False,
    on_progress: Callable[[int, str], Awaitable[None]] | None = None,
) -> dict:
    """Run the complete pipeline: PROFILE → SCHEMA_CHECK → DRIFT → VALIDATE → DETECT → TRUST_SCORE.

    The reference for schema and drift checks is the previous profiling snapshot
    unless ``reference_profile`` is given. The caller commits the session.
    """
    logger.info("Starting full pipeline for asset %s", asset_id)

    asset = await db.get(Asset, uuid.UUID(asset_id))
    asset_type = asset.asset_type if asset else "unknown"

    if asset is not None and reference_profile is None:
        snapshots = await data_access.recent_snapshots(db, asset.id, 1)
        candidate = snapshots[0].columns_json if snapshots else None
        if candidate and isinstance(candidate.get("columns"), list):
            reference_profile = candidate

    async def progress(percent: int, stage: str) -> None:
        if on_progress:
            await on_progress(percent, stage)

    started = time.monotonic()
    try:
        profile = await run_profiling_job(asset_id, org_id, db, reference_profile, incremental)
    except Exception:
        profiling_job_duration_seconds.labels(asset_type, "failed").observe(time.monotonic() - started)
        raise
    profiling_job_duration_seconds.labels(asset_type, "completed").observe(time.monotonic() - started)

    if not profile["columns"]:
        return {"profile": profile, "skipped": "no profiling data available for this asset"}

    schema = await run_schema_check(asset_id, org_id, profile, reference_profile, db)
    drift_reference = await _drift_reference(db, asset) if asset is not None else reference_profile
    drift = await run_drift_check(asset_id, org_id, profile, drift_reference or reference_profile, db)

    if asset is not None:
        await data_access.save_snapshot(db, uuid.UUID(org_id), asset, profile, schema["schema_hash"])
        asset.row_count = profile["row_count"]

    await progress(60, "validate")
    previous_columns = (reference_profile or {}).get("columns")
    validation = await run_validation_job(asset_id, org_id, profile, db, previous_columns)
    await progress(75, "detect")
    anomaly = {"anomalies_found": 0}
    if asset is not None:
        anomaly = await detect_for_asset(db, uuid.UUID(org_id), asset, profile)
    await progress(90, "trust_score")
    trust = await update_trust_score(db, asset, profile) if asset is not None else None
    if asset is not None:
        asset.freshness_status = "fresh"
        emit(db, EventType.PROFILING_COMPLETE, "asset", asset.id, f"Profiled {asset.name}")
        if schema.get("has_changes"):
            emit(
                db,
                EventType.SCHEMA_CHANGED,
                "asset",
                asset.id,
                f"Schema of {asset.name} changed",
                severity="high" if schema.get("breaking") else "info",
            )

    logger.info("Full pipeline completed for asset %s", asset_id)
    summary = {**profile, "columns": [{k: v for k, v in c.items() if k != "quantiles"} for c in profile["columns"]]}
    return {
        "profile": summary,
        "schema_check": schema,
        "drift": drift,
        "validation": validation,
        "anomaly_detection": anomaly,
        "trust_score": trust,
    }
