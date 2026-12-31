"""Rule Validation Engine: strategy pattern with one executor per rule type.

Profile-based checks read the asset's profiling data. Checks that need rows
(pattern, referential, custom SQL, and date ranges) read the live source.
"""

from __future__ import annotations

import logging
import re
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

import pandas as pd
import sqlparse
from sqlparse import tokens as T

from app.connectors.base import QueryBudget
from app.metrics import rule_execution_total
from app.services.data_access import FileSource, LiveSource

logger = logging.getLogger(__name__)

DIMENSION_MAP: dict[str, str] = {
    "not_null": "completeness",
    "unique": "uniqueness",
    "range": "validity",
    "pattern": "validity",
    "freshness": "timeliness",
    "referential": "consistency",
    "distribution": "accuracy",
    "schema": "consistency",
    "cardinality": "uniqueness",
    "custom_sql": "validity",
}


@dataclass
class ExecutionResult:
    status: str  # pass, fail, error
    actual_value: str | None = None
    expected_value: str | None = None
    details: dict[str, Any] = field(default_factory=dict)
    execution_time_ms: float = 0.0


class RuleExecutor(ABC):
    """Base class for rule executors."""

    async def execute(
        self,
        rule_config: dict[str, Any],
        profile_data: dict[str, Any] | None = None,
        connector: LiveSource | None = None,
        asset_meta: dict[str, Any] | None = None,
    ) -> ExecutionResult:
        """Run the check, turning any failure into an ``error`` result."""
        start = time.monotonic()
        try:
            result = await self.check(rule_config or {}, profile_data, connector, asset_meta or {})
        except Exception as e:
            logger.warning("%s could not run: %s", type(self).__name__, e)
            result = ExecutionResult(status="error", details={"error": str(e) or type(e).__name__})
        result.execution_time_ms = _elapsed(start)
        return result

    @abstractmethod
    async def check(
        self, config: dict[str, Any], profile: dict[str, Any] | None, source: LiveSource | None, meta: dict[str, Any]
    ) -> ExecutionResult: ...


def _verdict(passed: bool, actual: str, expected: str, **details: Any) -> ExecutionResult:
    return ExecutionResult(
        status="pass" if passed else "fail", actual_value=actual, expected_value=expected, details=details
    )


def _first(config: dict[str, Any], *keys: str, default: Any = None) -> Any:
    """First configured value among alternative parameter names."""
    for key in keys:
        if config.get(key) is not None:
            return config[key]
    return default


def _require(value: Any, message: str) -> Any:
    if value is None or value == "":
        raise ValueError(message)
    return value


def _column_of(config: dict[str, Any], profile: dict | None) -> dict[str, Any]:
    name = _require(_first(config, "column", "column_name"), "No column configured")
    column = _find_column_profile(profile, name)
    if column is None:
        raise ValueError(f"Column '{name}' not found in profile")
    return column


def _budget(config: dict[str, Any], max_rows: int, max_seconds: float) -> QueryBudget:
    """Rules may tighten the query limits but not raise them."""
    return QueryBudget(
        max_rows=min(int(config.get("max_rows", max_rows)), max_rows),
        max_seconds=min(float(config.get("max_seconds", max_seconds)), max_seconds),
        read_only=True,
    )


class NotNullExecutor(RuleExecutor):
    async def check(
        self, config: dict[str, Any], profile: dict[str, Any] | None, source: LiveSource | None, meta: dict[str, Any]
    ) -> ExecutionResult:
        column = _column_of(config, profile)
        threshold = float(config.get("threshold", 0.0))
        null_pct = column.get("null_pct", 0.0)
        return _verdict(
            null_pct <= threshold,
            f"{null_pct}%",
            f"<= {threshold}% null",
            null_pct=null_pct,
            null_count=column.get("null_count", 0),
        )


class UniqueExecutor(RuleExecutor):
    async def check(
        self, config: dict[str, Any], profile: dict[str, Any] | None, source: LiveSource | None, meta: dict[str, Any]
    ) -> ExecutionResult:
        column = _column_of(config, profile)
        threshold = float(config.get("threshold", 100.0))
        non_null = column.get("row_count", 0) - column.get("null_count", 0)
        unique = column.get("unique_count", 0)
        unique_pct = (unique / non_null) * 100.0 if non_null else 100.0
        return _verdict(
            unique_pct >= threshold,
            f"{unique_pct:.2f}%",
            f">= {threshold}% unique",
            unique_count=unique,
            non_null_count=non_null,
        )


class RangeExecutor(RuleExecutor):
    async def check(
        self, config: dict[str, Any], profile: dict[str, Any] | None, source: LiveSource | None, meta: dict[str, Any]
    ) -> ExecutionResult:
        column = _column_of(config, profile)
        low, high = config.get("min"), config.get("max")
        if low is None and high is None:
            raise ValueError("Range rule needs 'min' or 'max'")
        actual_min, actual_max = column.get("min"), column.get("max")

        if actual_min is None or isinstance(low, str) or isinstance(high, str):
            # Dates are not summarised in the profile, so compare the data itself.
            if source is None:
                raise ValueError("Range check on a non-numeric column needs a live data source")
            actual_min, actual_max = await source.min_max(column["column_name"], _budget(config, 100_000, 30.0))
            if actual_min is None:
                raise ValueError("Column has no values")
            actual_min, actual_max, low, high = _comparable(actual_min, actual_max, low, high)

        passed = (low is None or actual_min >= low) and (high is None or actual_max <= high)
        return _verdict(
            bool(passed),
            f"[{actual_min}, {actual_max}]",
            f"[{low}, {high}]",
            actual_min=str(actual_min),
            actual_max=str(actual_max),
        )


def _comparable(actual_min: Any, actual_max: Any, low: Any, high: Any) -> Any:
    """Coerce values and bounds to numbers, or failing that to timestamps."""
    values = (actual_min, actual_max, low, high)
    try:
        return tuple(None if v is None else float(v) for v in values)
    except (TypeError, ValueError):
        return tuple(None if v is None else pd.to_datetime(v, utc=True) for v in values)


class PatternExecutor(RuleExecutor):
    async def check(
        self, config: dict[str, Any], profile: dict[str, Any] | None, source: LiveSource | None, meta: dict[str, Any]
    ) -> ExecutionResult:
        column = _require(_first(config, "column", "column_name"), "No column configured")
        pattern = _require(_first(config, "pattern", "regex"), "No pattern configured")
        if source is None:
            raise ValueError("Pattern check requires a live data source")
        threshold = float(config.get("threshold", 100.0))
        total, matched = await source.pattern_counts(column, pattern, _budget(config, 100_000, 30.0))
        match_pct = (matched / total) * 100.0 if total else 100.0
        return _verdict(
            match_pct >= threshold,
            f"{match_pct:.2f}%",
            f">= {threshold}% matching",
            total=total,
            matched=matched,
            pattern=pattern,
        )


class FreshnessExecutor(RuleExecutor):
    """Age of the newest value in a timestamp column, or else of the data itself."""

    async def check(
        self, config: dict[str, Any], profile: dict[str, Any] | None, source: LiveSource | None, meta: dict[str, Any]
    ) -> ExecutionResult:
        sla_hours = float(_first(config, "sla_hours", "max_age_hours", default=24.0))
        column = _first(config, "column", "column_name")
        if column:
            if source is None:
                raise ValueError("Column freshness requires a live data source")
            _, newest = await source.min_max(column, _budget(config, 100_000, 30.0))
            last = None if newest is None else pd.to_datetime(newest, utc=True).to_pydatetime()
        else:
            last = meta.get("data_updated_at") or meta.get("last_profiled_at")
        if last is None:
            return _verdict(False, "never", f"<= {sla_hours}h", reason="No data timestamp available")
        if isinstance(last, str):
            last = datetime.fromisoformat(last)
        if last.tzinfo is None:
            last = last.replace(tzinfo=UTC)
        age = (datetime.now(UTC) - last).total_seconds() / 3600.0
        return _verdict(age <= sla_hours, f"{age:.1f}h", f"<= {sla_hours}h", age_hours=round(age, 2))


class ReferentialExecutor(RuleExecutor):
    async def check(
        self, config: dict[str, Any], profile: dict[str, Any] | None, source: LiveSource | None, meta: dict[str, Any]
    ) -> ExecutionResult:
        column = _require(_first(config, "source_column", "column", "column_name"), "No source column configured")
        table = _require(_first(config, "target_table", "reference_table"), "No target table configured")
        target_column = _first(config, "target_column", "reference_column", default=column)
        if source is None:
            raise ValueError("Referential check requires a live data source")
        target = meta.get("assets", {}).get(table)
        if target is None:
            raise ValueError(f"Referenced table '{table}' is not a registered asset")
        budget = _budget(config, 100_000, 30.0)

        if isinstance(source, FileSource):
            target_source = meta.get("sources", {}).get(table)
            if not isinstance(target_source, FileSource):
                raise ValueError(f"No readable data for referenced table '{table}'")
            frame, ref_frame = await source.frame(), await target_source.frame()
            if column not in frame.columns or target_column not in ref_frame.columns:
                raise ValueError("Referential columns not found in data")
            values = frame[column].dropna()
            orphans = int((~values.isin(ref_frame[target_column].dropna())).sum())
        else:
            orphans = await source.orphan_count(column, target, target_column, budget)

        return _verdict(orphans == 0, str(orphans), "0 orphan rows", orphan_count=orphans)


class DistributionExecutor(RuleExecutor):
    async def check(
        self, config: dict[str, Any], profile: dict[str, Any] | None, source: LiveSource | None, meta: dict[str, Any]
    ) -> ExecutionResult:
        column = _column_of(config, profile)
        mean, stddev = column.get("mean"), column.get("stddev")
        mean_min, mean_max = config.get("mean_min"), config.get("mean_max")
        stddev_max = _first(config, "stddev_max", "max_stddev")
        if mean_min is None and mean_max is None and stddev_max is None:
            raise ValueError("Distribution rule needs 'mean_min', 'mean_max' or 'stddev_max'")
        if mean is None or (stddev_max is not None and stddev is None):
            raise ValueError("No numeric statistics for this column")
        passed = (
            (mean_min is None or mean >= mean_min)
            and (mean_max is None or mean <= mean_max)
            and (stddev_max is None or stddev <= stddev_max)
        )
        return _verdict(
            passed,
            f"mean={mean}, stddev={stddev}",
            f"mean in [{mean_min}, {mean_max}], stddev <= {stddev_max}",
            mean=mean,
            stddev=stddev,
        )


class SchemaExecutor(RuleExecutor):
    """With ``expected_columns``, compare to them; otherwise require no column to disappear."""

    async def check(
        self, config: dict[str, Any], profile: dict[str, Any] | None, source: LiveSource | None, meta: dict[str, Any]
    ) -> ExecutionResult:
        if not profile or not profile.get("columns"):
            raise ValueError("No profile data")
        actual = {c["column_name"]: {c.get("data_type"), c.get("logical_type")} for c in profile["columns"]}
        expected_columns = config.get("expected_columns")
        if not expected_columns:
            previous = meta.get("previous_columns")
            if previous is None:
                previous = profile["columns"]
            expected_columns = [{"name": c["column_name"]} for c in previous]
        expected = {c["name"]: c.get("data_type", "any") for c in expected_columns}

        missing = sorted(set(expected) - set(actual))
        extra = sorted(set(actual) - set(expected))
        mismatches = [
            {"column": name, "expected": dtype, "actual": sorted(t for t in actual[name] if t)}
            for name, dtype in expected.items()
            if name in actual and dtype != "any" and dtype not in actual[name]
        ]
        return _verdict(
            not missing and not mismatches,
            f"{len(actual)} columns",
            f"{len(expected)} columns",
            missing=missing,
            extra=extra,
            type_mismatches=mismatches,
        )


class CardinalityExecutor(RuleExecutor):
    async def check(
        self, config: dict[str, Any], profile: dict[str, Any] | None, source: LiveSource | None, meta: dict[str, Any]
    ) -> ExecutionResult:
        column = _column_of(config, profile)
        distinct = column.get("unique_count", 0)
        allowed = config.get("allowed_values")
        if allowed:
            if source is None:
                raise ValueError("Allowed-value check requires a live data source")
            values = await source.distinct_values(column["column_name"], _budget(config, 100_000, 30.0))
            permitted = {str(v) for v in allowed}
            unexpected = sorted({str(v) for v in values} - permitted)
            return _verdict(
                not unexpected,
                f"{len(unexpected)} unexpected values",
                f"values in {sorted(permitted)}",
                unexpected=unexpected[:20],
            )
        low = _first(config, "min", "min_distinct", default=0)
        high = _first(config, "max", "max_distinct")
        passed = distinct >= low and (high is None or distinct <= high)
        return _verdict(passed, str(distinct), f"[{low}, {high}]", distinct_count=distinct)


class CustomSQLExecutor(RuleExecutor):
    """The query selects violations: rows, or a single count of them."""

    async def check(
        self, config: dict[str, Any], profile: dict[str, Any] | None, source: LiveSource | None, meta: dict[str, Any]
    ) -> ExecutionResult:
        query = _require(_first(config, "query", "sql"), "No query configured")
        if not is_safe_select(query):
            raise PermissionError("Only a single read-only SELECT statement is allowed")
        if source is None:
            raise ValueError("Custom SQL requires a live data source")
        df = await source.run_select(query.strip().rstrip(";"), _budget(config, 1_000, 10.0))
        violations = len(df)
        if df.shape == (1, 1) and str(df.columns[0]).lower().startswith(("count", "violation")):
            violations = int(df.iloc[0, 0] or 0)
        threshold = int(config.get("threshold", 0))
        return _verdict(violations <= threshold, str(violations), f"<= {threshold} violations", violations=violations)


EXECUTOR_REGISTRY: dict[str, type[RuleExecutor]] = {
    "not_null": NotNullExecutor,
    "unique": UniqueExecutor,
    "range": RangeExecutor,
    "pattern": PatternExecutor,
    "freshness": FreshnessExecutor,
    "referential": ReferentialExecutor,
    "distribution": DistributionExecutor,
    "schema": SchemaExecutor,
    "cardinality": CardinalityExecutor,
    "custom_sql": CustomSQLExecutor,
}


def get_executor(rule_type: str) -> RuleExecutor:
    cls = EXECUTOR_REGISTRY.get(rule_type)
    if cls is None:
        raise ValueError(f"Unknown rule type: {rule_type}")
    return cls()


async def execute_rule(
    rule_type: str,
    rule_config: dict[str, Any],
    profile_data: dict[str, Any] | None = None,
    connector: Any | None = None,
    asset_meta: dict[str, Any] | None = None,
) -> ExecutionResult:
    executor = get_executor(rule_type)
    result = await executor.execute(rule_config, profile_data, connector, asset_meta)
    rule_execution_total.labels(rule_type, result.status).inc()
    return result


def compute_dimension_scores(results: list[tuple[str, str]]) -> dict[str, float]:
    """Pass rate per DAMA-DMBOK dimension from (rule_type, status) pairs.

    Rules that could not run say nothing about the data, so they are left out.
    """
    counts: dict[str, list[int]] = {}
    for rule_type, status in results:
        if status == "error":
            continue
        passed_total = counts.setdefault(DIMENSION_MAP.get(rule_type, "validity"), [0, 0])
        passed_total[0] += status == "pass"
        passed_total[1] += 1
    return {dim: round(passed / total * 100.0, 2) for dim, (passed, total) in counts.items()}


def _find_column_profile(profile_data: dict | None, column_name: str | None) -> dict | None:
    if not profile_data or not column_name:
        return None
    for col in profile_data.get("columns", []):
        if col.get("column_name") == column_name:
            return dict(col)
    return None


def _elapsed(start: float) -> float:
    return round((time.monotonic() - start) * 1000, 2)


_FORBIDDEN_WORDS = {"INTO", "COPY", "CALL", "DO", "SET", "ATTACH", "PRAGMA", "VACUUM", "LOCK", "GRANT", "REVOKE"}
_FORBIDDEN_FUNCTIONS = re.compile(
    r"\b(pg_sleep|pg_read\w*|pg_ls_\w+|pg_terminate_backend|pg_cancel_backend|pg_reload_conf|"
    r"set_config|nextval|setval|lo_import|lo_export|dblink\w*|load_extension)\b",
    re.IGNORECASE,
)


def is_safe_select(query: str) -> bool:
    """Accept exactly one SELECT with no data-changing keyword or risky function.

    This is the first line of defence; execution is also read-only.
    """
    statements = [s for s in sqlparse.parse(query) if str(s).strip(" \t\r\n;")]
    if len(statements) != 1 or statements[0].get_type() != "SELECT":
        return False
    for token in statements[0].flatten():
        if token.ttype in T.Literal.String.Single:
            continue
        if token.ttype in T.Keyword.DDL:
            return False
        if token.ttype in T.Keyword.DML and token.normalized.upper() != "SELECT":
            return False
        if token.ttype in T.Keyword and token.normalized.upper() in _FORBIDDEN_WORDS:
            return False
        if _FORBIDDEN_FUNCTIONS.search(token.value):
            return False
    return True
