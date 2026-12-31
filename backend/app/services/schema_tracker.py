"""Schema Change Detection — track column additions, removals, type changes, renames."""

from __future__ import annotations

import hashlib
import logging
import uuid
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.anomaly import Anomaly
from app.models.asset import Asset
from app.models.lineage import LineageEdge
from app.models.schema_change import SchemaChangeEvent

logger = logging.getLogger(__name__)


class ChangeSeverity:
    BREAKING = "breaking"
    NON_BREAKING = "non_breaking"


@dataclass
class SchemaChange:
    change_type: str  # addition, removal, type_change, rename
    column_name: str
    previous_value: str | None = None
    current_value: str | None = None
    severity: str = ChangeSeverity.NON_BREAKING


@dataclass
class SchemaChangeReport:
    schema_hash: str
    previous_hash: str | None
    has_changes: bool = False
    changes: list[SchemaChange] = field(default_factory=list)
    breaking_count: int = 0
    non_breaking_count: int = 0

    def __post_init__(self) -> None:
        self.breaking_count = sum(1 for c in self.changes if c.severity == ChangeSeverity.BREAKING)
        self.non_breaking_count = sum(1 for c in self.changes if c.severity == ChangeSeverity.NON_BREAKING)
        self.has_changes = len(self.changes) > 0


def _column_name(col: dict[str, Any]) -> str:
    return str(col.get("column_name", col.get("name", "")))


def _column_type(col: dict[str, Any]) -> str:
    return str(col.get("logical_type") or col.get("data_type", "unknown"))


def compute_schema_hash(columns: list[dict[str, Any]]) -> str:
    parts = [
        f"{_column_name(c)}:{_column_type(c)}" + (f":{c['is_nullable']}" if "is_nullable" in c else "")
        for c in sorted(columns, key=_column_name)
    ]
    payload = "|".join(parts)
    return hashlib.sha256(payload.encode()).hexdigest()


def _levenshtein(s1: str, s2: str) -> int:
    if len(s1) < len(s2):
        return _levenshtein(s2, s1)
    if len(s2) == 0:
        return len(s1)
    prev_row = list(range(len(s2) + 1))
    for i, c1 in enumerate(s1):
        curr_row = [i + 1]
        for j, c2 in enumerate(s2):
            cost = 0 if c1 == c2 else 1
            curr_row.append(min(curr_row[j] + 1, prev_row[j + 1] + 1, prev_row[j] + cost))
        prev_row = curr_row
    return prev_row[-1]


def detect_schema_changes(
    previous_columns: list[dict[str, Any]],
    current_columns: list[dict[str, Any]],
    previous_hash: str | None = None,
) -> SchemaChangeReport:
    current_hash = compute_schema_hash(current_columns)

    if previous_hash and previous_hash == current_hash:
        return SchemaChangeReport(schema_hash=current_hash, previous_hash=previous_hash)

    prev_map = {_column_name(c): _column_type(c) for c in previous_columns}
    curr_map = {_column_name(c): _column_type(c) for c in current_columns}

    prev_names = set(prev_map)
    curr_names = set(curr_map)

    added = curr_names - prev_names
    removed = prev_names - curr_names
    common = prev_names & curr_names

    changes: list[SchemaChange] = []

    renames: dict[str, str] = {}
    unmatched_added = set(added)
    for rem_name in sorted(removed):
        candidates = []
        for add_name in unmatched_added:
            dist = _levenshtein(rem_name.lower(), add_name.lower())
            # Short names are all "close" to each other, so also require overlap and the same type.
            if dist < 3 and dist < len(rem_name) / 2 and prev_map[rem_name] == curr_map[add_name]:
                candidates.append((dist, add_name))
        if candidates:
            best_match = min(candidates)[1]
            renames[rem_name] = best_match
            unmatched_added.discard(best_match)

    for old_name, new_name in renames.items():
        changes.append(
            SchemaChange(
                change_type="rename",
                column_name=new_name,
                previous_value=old_name,
                current_value=new_name,
                severity=ChangeSeverity.BREAKING,  # queries using the old name stop working
            )
        )

    for col_name in removed - set(renames):
        changes.append(
            SchemaChange(
                change_type="removal",
                column_name=col_name,
                previous_value=prev_map[col_name],
                severity=ChangeSeverity.BREAKING,
            )
        )

    for col_name in unmatched_added:
        changes.append(
            SchemaChange(
                change_type="addition",
                column_name=col_name,
                current_value=curr_map[col_name],
                severity=ChangeSeverity.NON_BREAKING,
            )
        )

    for col_name in common:
        if "unknown" in (prev_map[col_name], curr_map[col_name]):
            continue  # an all-null column carries no type information
        if prev_map[col_name] != curr_map[col_name]:
            changes.append(
                SchemaChange(
                    change_type="type_change",
                    column_name=col_name,
                    previous_value=prev_map[col_name],
                    current_value=curr_map[col_name],
                    severity=ChangeSeverity.BREAKING,
                )
            )

    # Declared nullability, where the source reports it (not inferred from the data).
    declared = {_column_name(c): c["is_nullable"] for c in previous_columns if "is_nullable" in c}
    for col in current_columns:
        name = _column_name(col)
        if name in declared and "is_nullable" in col and declared[name] != col["is_nullable"]:
            changes.append(
                SchemaChange(
                    change_type="nullability_change",
                    column_name=name,
                    previous_value="nullable" if declared[name] else "not null",
                    current_value="nullable" if col["is_nullable"] else "not null",
                    severity=ChangeSeverity.NON_BREAKING if col["is_nullable"] else ChangeSeverity.BREAKING,
                )
            )

    if previous_hash is None:
        previous_hash = compute_schema_hash(previous_columns)

    return SchemaChangeReport(
        schema_hash=current_hash,
        previous_hash=previous_hash,
        changes=changes,
    )


async def record_schema_changes(
    db: AsyncSession, org_id: uuid.UUID, asset: Asset, report: SchemaChangeReport
) -> list[uuid.UUID]:
    """Store change events; on breaking changes raise anomalies here and downstream.

    Returns the ids of the downstream assets that were flagged.
    """
    for change in report.changes:
        db.add(
            SchemaChangeEvent(
                asset_id=asset.id,
                change_type=change.change_type,
                column_name=change.column_name,
                previous_value=change.previous_value,
                current_value=change.current_value,
                severity=change.severity,
                schema_hash=report.schema_hash,
            )
        )

    if not report.breaking_count:
        return []

    columns = ", ".join(sorted(c.column_name for c in report.changes if c.severity == ChangeSeverity.BREAKING))
    db.add(
        Anomaly(
            org_id=org_id,
            asset_id=asset.id,
            metric_name="schema_change",
            severity="high",
            status="open",
            actual_value=float(report.breaking_count),
            description=f"Breaking schema change in {asset.name}: {columns}",
        )
    )

    downstream = await downstream_assets(db, asset.id)
    for asset_id in downstream:
        db.add(
            Anomaly(
                org_id=org_id,
                asset_id=asset_id,
                metric_name="upstream_schema_change",
                severity="medium",
                status="open",
                actual_value=float(report.breaking_count),
                description=f"Upstream asset {asset.name} has a breaking schema change: {columns}",
            )
        )
    return downstream


async def downstream_assets(db: AsyncSession, asset_id: uuid.UUID) -> list[uuid.UUID]:
    """Every asset reachable from this one through lineage edges (cycle safe)."""
    seen = {asset_id}
    frontier = [asset_id]
    found: list[uuid.UUID] = []
    while frontier:
        result = await db.execute(select(LineageEdge.target_asset_id).where(LineageEdge.source_asset_id.in_(frontier)))
        frontier = []
        for target in result.scalars().all():
            if target not in seen:
                seen.add(target)
                frontier.append(target)
                found.append(target)
    return found
