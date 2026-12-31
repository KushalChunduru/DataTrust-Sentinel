"""Incremental profiling and profile comparison service."""

import logging
from typing import Any

logger = logging.getLogger(__name__)


async def profile_incremental(
    asset_id: str,
    previous_profile: dict[str, Any] | None,
    new_data_stats: dict[str, Any],
    mode: str = "full",
) -> dict[str, Any]:
    if not previous_profile or mode == "full":
        return new_data_stats

    return _merge_profiles(previous_profile, new_data_stats)


def _merge_profiles(old: dict[str, Any], new: dict[str, Any]) -> dict[str, Any]:
    merged = {**old}
    old_n = old.get("row_count", 0)
    new_n = new.get("row_count", 0)
    total_n = old_n + new_n

    if total_n == 0:
        return merged

    merged["row_count"] = total_n
    merged["null_count"] = old.get("null_count", 0) + new.get("null_count", 0)

    if "columns" in old and "columns" in new:
        merged["columns"] = {}
        all_cols = set(list(old.get("columns", {}).keys()) + list(new.get("columns", {}).keys()))
        for col in all_cols:
            old_col = old.get("columns", {}).get(col, {})
            new_col = new.get("columns", {}).get(col, {})
            if old_col and new_col:
                merged["columns"][col] = _merge_column_stats(old_col, new_col, old_n, new_n)
            elif new_col:
                merged["columns"][col] = new_col
            else:
                merged["columns"][col] = old_col

    return merged


def _merge_column_stats(
    old: dict[str, Any], new: dict[str, Any], old_n: int, new_n: int
) -> dict[str, Any]:
    total = old_n + new_n
    merged = {**old}

    if "mean" in old and "mean" in new and total > 0:
        merged["mean"] = (old["mean"] * old_n + new["mean"] * new_n) / total

    if "min" in old and "min" in new:
        merged["min"] = min(old["min"], new["min"])

    if "max" in old and "max" in new:
        merged["max"] = max(old["max"], new["max"])

    if "null_count" in old and "null_count" in new:
        merged["null_count"] = old["null_count"] + new["null_count"]
        merged["null_pct"] = (merged["null_count"] / total * 100) if total else 0

    if "distinct_count" in old and "distinct_count" in new:
        merged["distinct_count"] = max(old["distinct_count"], new["distinct_count"])

    return merged


async def compare_profiles(
    profile_a: dict[str, Any],
    profile_b: dict[str, Any],
    significance_threshold: float = 2.0,
) -> list[dict[str, Any]]:
    diffs: list[dict[str, Any]] = []
    cols_a = profile_a.get("columns", {})
    cols_b = profile_b.get("columns", {})
    all_cols = set(list(cols_a.keys()) + list(cols_b.keys()))

    for col in sorted(all_cols):
        a = cols_a.get(col, {})
        b = cols_b.get(col, {})

        for metric in ["mean", "min", "max", "null_pct", "distinct_count"]:
            val_a = a.get(metric)
            val_b = b.get(metric)
            if val_a is not None and val_b is not None:
                delta = val_b - val_a
                delta_pct = (delta / val_a * 100) if val_a != 0 else (100.0 if delta != 0 else 0.0)
                significant = abs(delta_pct) > significance_threshold * 10
                diffs.append({
                    "column": col,
                    "metric": metric,
                    "value_a": val_a,
                    "value_b": val_b,
                    "delta": round(delta, 4),
                    "delta_pct": round(delta_pct, 2),
                    "significant": significant,
                })

    return diffs
