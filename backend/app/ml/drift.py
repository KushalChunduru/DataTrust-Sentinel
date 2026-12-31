"""Drift detection — PSI, KS, JSD, Chi-squared tests."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

import numpy as np
from numpy.typing import NDArray
from scipy import stats

logger = logging.getLogger(__name__)


class DriftSeverity(StrEnum):
    NONE = "none"
    MODERATE = "moderate"
    SIGNIFICANT = "significant"


@dataclass
class DriftResult:
    test_name: str
    statistic: float
    p_value: float | None
    severity: DriftSeverity
    details: dict[str, Any] = field(default_factory=dict)


@dataclass
class ColumnDriftReport:
    column_name: str
    results: list[DriftResult] = field(default_factory=list)
    overall_severity: DriftSeverity = DriftSeverity.NONE

    def __post_init__(self) -> None:
        if self.results:
            severities = [r.severity for r in self.results]
            if DriftSeverity.SIGNIFICANT in severities:
                self.overall_severity = DriftSeverity.SIGNIFICANT
            elif DriftSeverity.MODERATE in severities:
                self.overall_severity = DriftSeverity.MODERATE


@dataclass
class AssetDriftReport:
    columns: list[ColumnDriftReport] = field(default_factory=list)
    has_drift: bool = False
    summary: dict[str, int] = field(default_factory=dict)

    def __post_init__(self) -> None:
        none_count = moderate_count = significant_count = 0
        for col in self.columns:
            if col.overall_severity == DriftSeverity.SIGNIFICANT:
                significant_count += 1
            elif col.overall_severity == DriftSeverity.MODERATE:
                moderate_count += 1
            else:
                none_count += 1
        self.has_drift = (moderate_count + significant_count) > 0
        self.summary = {"none": none_count, "moderate": moderate_count, "significant": significant_count}


def compute_psi(reference: NDArray, current: NDArray, bins: int = 10) -> DriftResult:
    """Population Stability Index."""
    combined = np.concatenate([reference, current])
    bin_edges = np.histogram_bin_edges(combined, bins=bins)

    ref_counts, _ = np.histogram(reference, bins=bin_edges)
    cur_counts, _ = np.histogram(current, bins=bin_edges)

    ref_pct = (ref_counts + 1e-6) / (ref_counts.sum() + bins * 1e-6)
    cur_pct = (cur_counts + 1e-6) / (cur_counts.sum() + bins * 1e-6)

    psi = float(np.sum((cur_pct - ref_pct) * np.log(cur_pct / ref_pct)))

    if psi > 0.25:
        severity = DriftSeverity.SIGNIFICANT
    elif psi > 0.1:
        severity = DriftSeverity.MODERATE
    else:
        severity = DriftSeverity.NONE

    return DriftResult(
        test_name="psi", statistic=round(psi, 6), p_value=None, severity=severity, details={"bins": bins}
    )


def compute_ks(reference: NDArray, current: NDArray) -> DriftResult:
    """Kolmogorov-Smirnov two-sample test."""
    stat, p_value = stats.ks_2samp(reference, current)
    severity = DriftSeverity.SIGNIFICANT if p_value < 0.01 else DriftSeverity.NONE
    return DriftResult(
        test_name="ks", statistic=round(float(stat), 6), p_value=round(float(p_value), 6), severity=severity
    )


def compute_jsd(reference: NDArray, current: NDArray, bins: int = 10) -> DriftResult:
    """Jensen-Shannon Divergence (sqrt form)."""
    combined = np.concatenate([reference, current])
    bin_edges = np.histogram_bin_edges(combined, bins=bins)

    ref_counts, _ = np.histogram(reference, bins=bin_edges)
    cur_counts, _ = np.histogram(current, bins=bin_edges)

    ref_prob = (ref_counts + 1e-10) / ref_counts.sum()
    cur_prob = (cur_counts + 1e-10) / cur_counts.sum()

    m = 0.5 * (ref_prob + cur_prob)
    jsd_value = 0.5 * float(np.sum(ref_prob * np.log(ref_prob / m))) + 0.5 * float(
        np.sum(cur_prob * np.log(cur_prob / m))
    )
    sqrt_jsd = float(np.sqrt(max(jsd_value, 0.0)))

    if sqrt_jsd > 0.3:
        severity = DriftSeverity.SIGNIFICANT
    elif sqrt_jsd > 0.1:
        severity = DriftSeverity.MODERATE
    else:
        severity = DriftSeverity.NONE

    return DriftResult(test_name="jsd", statistic=round(sqrt_jsd, 6), p_value=None, severity=severity)


def compute_chi2(reference_counts: NDArray, current_counts: NDArray) -> DriftResult:
    """Chi-squared test for categorical distributions."""
    contingency = np.vstack([reference_counts, current_counts])
    zero_cols = contingency.sum(axis=0) == 0
    contingency = contingency[:, ~zero_cols]

    if contingency.shape[1] < 2:
        return DriftResult(
            test_name="chi2",
            statistic=0.0,
            p_value=1.0,
            severity=DriftSeverity.NONE,
            details={"note": "insufficient categories"},
        )

    stat, p_value, dof, _ = stats.chi2_contingency(contingency)
    severity = DriftSeverity.SIGNIFICANT if p_value < 0.01 else DriftSeverity.NONE
    return DriftResult(
        test_name="chi2",
        statistic=round(float(stat), 6),
        p_value=round(float(p_value), 6),
        severity=severity,
        details={"dof": int(dof)},
    )


def detect_numeric_drift(
    reference: NDArray,
    current: NDArray,
    column_name: str = "unknown",
) -> ColumnDriftReport:
    results = []
    try:
        results.append(compute_psi(reference, current))
    except Exception as e:
        logger.warning("PSI failed for %s: %s", column_name, e)
    try:
        results.append(compute_ks(reference, current))
    except Exception as e:
        logger.warning("KS failed for %s: %s", column_name, e)
    try:
        results.append(compute_jsd(reference, current))
    except Exception as e:
        logger.warning("JSD failed for %s: %s", column_name, e)
    return ColumnDriftReport(column_name=column_name, results=results)


def detect_categorical_drift(
    reference_counts: NDArray,
    current_counts: NDArray,
    column_name: str = "unknown",
) -> ColumnDriftReport:
    results = []
    try:
        results.append(compute_chi2(reference_counts, current_counts))
    except Exception as e:
        logger.warning("Chi2 failed for %s: %s", column_name, e)
    return ColumnDriftReport(column_name=column_name, results=results)


def detect_drift_from_profiles(
    reference_profile: dict[str, Any],
    current_profile: dict[str, Any],
) -> AssetDriftReport:
    """Compare two profiling run results and detect drift per column.

    Numeric columns are compared on the quantiles kept by the profiler,
    other columns on their category counts.
    """
    ref_cols = {c["column_name"]: c for c in reference_profile.get("columns", [])}

    reports = []
    for cur_col in current_profile.get("columns", []):
        col_name = cur_col["column_name"]
        ref_col = ref_cols.get(col_name)
        if ref_col is None:
            continue

        ref_values = ref_col.get("quantiles") or ref_col.get("sample")
        cur_values = cur_col.get("quantiles") or cur_col.get("sample")
        if ref_values and cur_values:
            reports.append(
                detect_numeric_drift(
                    np.asarray(ref_values, dtype=np.float64),
                    np.asarray(cur_values, dtype=np.float64),
                    col_name,
                )
            )
        elif ref_col.get("top_values") and cur_col.get("top_values"):
            if _is_identifier(ref_col) or _is_identifier(cur_col):
                continue
            keys = sorted(set(ref_col["top_values"]) | set(cur_col["top_values"]))
            reports.append(
                detect_categorical_drift(_category_counts(ref_col, keys), _category_counts(cur_col, keys), col_name)
            )

    return AssetDriftReport(columns=reports)


def _is_identifier(col: dict) -> bool:
    """Near-unique text columns have no meaningful category distribution."""
    non_null = col.get("row_count", 0) - col.get("null_count", 0)
    return bool(non_null > 20 and col.get("unique_count", 0) > 0.9 * non_null)


def _category_counts(col: dict, keys: list[str]) -> NDArray:
    """Counts per category plus a final bucket for values outside the listed ones."""
    top = col["top_values"]
    counts = [top.get(k, 0) for k in keys]
    non_null = col.get("row_count", 0) - col.get("null_count", 0)
    counts.append(max(non_null - sum(top.values()), 0))
    return np.array(counts, dtype=np.float64)


def drift_to_metrics(report: AssetDriftReport) -> list[dict[str, Any]]:
    """Convert drift report to metric_timeseries entries with drift_ prefix."""
    metrics = []
    for col_report in report.columns:
        for result in col_report.results:
            metrics.append(
                {
                    "metric_name": f"drift_{result.test_name}",
                    "column_name": col_report.column_name,
                    "value": result.statistic,
                    "severity": result.severity.value,
                    "p_value": result.p_value,
                }
            )
    return metrics


def drift_report_to_dict(report: AssetDriftReport) -> dict[str, Any]:
    return {
        "has_drift": report.has_drift,
        "summary": report.summary,
        "columns": [
            {
                "column": col.column_name,
                "severity": col.overall_severity.value,
                "tests": [
                    {"test": r.test_name, "statistic": r.statistic, "p_value": r.p_value, "severity": r.severity.value}
                    for r in col.results
                ],
            }
            for col in report.columns
        ],
    }
