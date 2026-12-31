"""Run stored rules against an asset, keep the results and refresh its trust score."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ml.trust_score import DEFAULT_WEIGHTS, calculate_trust_score
from app.models.anomaly import Anomaly
from app.models.asset import Asset, Column
from app.models.job import Job
from app.models.rule import Rule
from app.models.source import Source
from app.models.validation import ValidationResult, ValidationRun
from app.services import data_access
from app.services.rule_engine import ExecutionResult, compute_dimension_scores, execute_rule


async def _rule_config(db: AsyncSession, rule: Rule) -> dict[str, Any]:
    """Rule parameters, with the column filled in from ``column_id`` when omitted."""
    config = dict(rule.parameters or {})
    if rule.column_id and not config.get("column"):
        column = await db.get(Column, rule.column_id)
        if column:
            config["column"] = column.name
    return config


async def run_rules(
    db: AsyncSession,
    org_id: uuid.UUID,
    asset: Asset,
    rules: list[Rule],
    profile: dict[str, Any] | None = None,
    previous_columns: list[dict] | None = None,
) -> tuple[ValidationRun, list[tuple[Rule, ExecutionResult]]]:
    """Execute rules and store one ValidationRun with a result per rule."""
    snapshots = await data_access.recent_snapshots(db, asset.id)
    if profile is None:
        if snapshots:
            profile = snapshots[0].columns_json
            previous_columns = snapshots[1].columns_json["columns"] if len(snapshots) > 1 else None
        else:
            profile = await data_access.profile_asset(db, asset)

    live = await data_access.get_live_source(db, asset)
    path = data_access.file_path_of(await db.get(Source, asset.source_id))
    meta: dict[str, Any] = {
        "last_profiled_at": snapshots[0].captured_at if snapshots else None,
        "data_updated_at": datetime.fromtimestamp(path.stat().st_mtime, timezone.utc) if path else None,
        "previous_columns": previous_columns,
        "assets": {},
        "sources": {},
    }

    outcomes: list[tuple[Rule, ExecutionResult]] = []
    opened = [live] if live else []
    try:
        for rule in rules:
            config = await _rule_config(db, rule)
            table = config.get("target_table") or config.get("reference_table")
            if rule.rule_type == "referential" and table:
                target = await data_access.find_asset(db, org_id, table)
                if target:
                    target_live = await data_access.get_live_source(db, target)
                    if target_live:
                        opened.append(target_live)
                    meta["assets"][table] = target
                    meta["sources"][table] = target_live
            outcomes.append((rule, await execute_rule(rule.rule_type, config, profile, live, meta)))
    finally:
        for source in opened:
            if isinstance(source, data_access.PostgresSource):
                await source.close()

    statuses = [result.status for _, result in outcomes]
    job = Job(org_id=org_id, job_type="validation", status="completed", completed_at=datetime.now(timezone.utc))
    db.add(job)
    await db.flush()
    run = ValidationRun(
        job_id=job.id,
        asset_id=asset.id,
        total_rules=len(outcomes),
        passed=statuses.count("pass"),
        failed=statuses.count("fail"),
        error=statuses.count("error"),
    )
    db.add(run)
    await db.flush()
    for rule, result in outcomes:
        db.add(ValidationResult(
            validation_run_id=run.id,
            rule_id=rule.id,
            rule_version=rule.current_version,
            status=result.status,
            observed_value=result.actual_value,
            expected_value=result.expected_value,
            details={**result.details, "execution_time_ms": result.execution_time_ms},
            created_at=datetime.now(timezone.utc),
        ))
    await db.flush()
    return run, outcomes


async def latest_statuses(db: AsyncSession, asset_id: uuid.UUID) -> list[tuple[str, str]]:
    """(rule_type, status) of the most recent result of every enabled rule."""
    result = await db.execute(
        select(Rule.id, Rule.rule_type, ValidationResult.status)
        .join(ValidationResult, ValidationResult.rule_id == Rule.id)
        .where(Rule.asset_id == asset_id, Rule.enabled.is_(True))
        .order_by(ValidationResult.created_at.desc())
    )
    latest: dict[uuid.UUID, tuple[str, str]] = {}
    for rule_id, rule_type, status in result.all():
        latest.setdefault(rule_id, (rule_type, status))
    return list(latest.values())


async def update_trust_score(db: AsyncSession, asset: Asset, profile: dict[str, Any] | None = None) -> dict:
    """Recompute the asset's trust score.

    A dimension covered by rules takes their pass rate. Otherwise completeness
    comes from null cells, accuracy from columns without open anomalies, and the
    remaining dimensions have no evidence against them.
    """
    if profile is None:
        snapshots = await data_access.recent_snapshots(db, asset.id, 1)
        profile = snapshots[0].columns_json if snapshots else {}
    columns = profile.get("columns", [])

    result = await db.execute(
        select(Anomaly.id).where(Anomaly.asset_id == asset.id, Anomaly.status == "open")
    )
    open_anomalies = len(result.all())
    rule_scores = compute_dimension_scores(await latest_statuses(db, asset.id))

    base = calculate_trust_score(
        null_count=sum(c.get("null_count", 0) for c in columns),
        total_rows=profile.get("row_count", 0) * len(columns),
        anomaly_free_points=max(len(columns) - open_anomalies, 0),
        total_anomaly_points=len(columns),
    )
    scores = {d.name: rule_scores.get(d.name, d.score) for d in base.dimensions}
    overall = round(sum(scores[d] * w for d, w in DEFAULT_WEIGHTS.items()) / sum(DEFAULT_WEIGHTS.values()), 2)

    asset.quality_score = round(overall / 100.0, 4)  # the column stores a 0-1 fraction
    await db.flush()
    return {
        "overall": overall,
        "status": "healthy" if overall >= 85 else "warning" if overall >= 70 else "critical",
        "dimensions": [{"name": name, "score": score} for name, score in scores.items()],
        "dimension_scores_from_rules": rule_scores,
    }
