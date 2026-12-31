"""Merge the statistics of newly arrived rows into the previous full profile."""

from typing import Any


def merge_profiles(old: dict[str, Any], new: dict[str, Any]) -> dict[str, Any]:
    """Combine two profiles of disjoint rows. Columns are matched by name."""
    old_n, new_n = old.get("row_count", 0), new.get("row_count", 0)
    old_cols = {c["column_name"]: c for c in old.get("columns", [])}
    columns = [
        _merge_column(old_cols[c["column_name"]], c, old_n, new_n) if c["column_name"] in old_cols else c
        for c in new.get("columns", [])
    ]
    return {**new, "row_count": old_n + new_n, "columns": columns, "mode": "incremental"}


def _merge_column(old: dict[str, Any], new: dict[str, Any], old_n: int, new_n: int) -> dict[str, Any]:
    total = old_n + new_n
    nulls = old.get("null_count", 0) + new.get("null_count", 0)
    # Distributions and distinct counts cannot be added; the larger profile is the better estimate.
    merged = {**(old if old_n >= new_n else new)}
    merged.update(
        row_count=total,
        null_count=nulls,
        null_pct=round(nulls / total * 100, 2) if total else 0.0,
        unique_count=max(old.get("unique_count", 0), new.get("unique_count", 0)),
    )
    merged["unique_pct"] = round(merged["unique_count"] / total * 100, 2) if total else 0.0

    for key, pick in (("min", min), ("max", max)):
        values = [p[key] for p in (old, new) if p.get(key) is not None]
        if values:
            merged[key] = pick(values)

    weighted = [
        (p["mean"], n - p.get("null_count", 0)) for p, n in ((old, old_n), (new, new_n)) if p.get("mean") is not None
    ]
    count = sum(n for _, n in weighted)
    if count:
        merged["mean"] = round(sum(m * n for m, n in weighted) / count, 6)
    return merged
