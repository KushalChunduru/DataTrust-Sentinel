"""Per-column comparison of two profiles of the same asset."""

from statistics import pstdev
from typing import Any

METRICS = ("row_count", "null_pct", "unique_pct", "mean", "min", "max", "stddev")
FALLBACK_PCT = 10.0  # used until there is enough history to measure normal variation


def compare_profiles(
    a: dict[str, Any], b: dict[str, Any], history: list[dict[str, Any]] | None = None, sigmas: float = 2.0
) -> list[dict[str, Any]]:
    """Differences from ``a`` to ``b``.

    A change is significant when it exceeds ``sigmas`` standard deviations of the
    metric's variation across ``history`` (at least three profiles).
    """
    cols_a = {c["column_name"]: c for c in a.get("columns", [])}
    cols_b = {c["column_name"]: c for c in b.get("columns", [])}
    past = [{c["column_name"]: c for c in p.get("columns", [])} for p in history or []]

    diffs: list[dict[str, Any]] = []
    for column in sorted(set(cols_a) | set(cols_b)):
        if column not in cols_a or column not in cols_b:
            diffs.append(
                {
                    "column": column,
                    "metric": "presence",
                    "value_a": int(column in cols_a),
                    "value_b": int(column in cols_b),
                    "delta": None,
                    "delta_pct": None,
                    "significant": True,
                }
            )
            continue
        for metric in METRICS:
            value_a, value_b = cols_a[column].get(metric), cols_b[column].get(metric)
            if value_a is None or value_b is None:
                continue
            delta = value_b - value_a
            delta_pct = delta / abs(value_a) * 100 if value_a else (100.0 if delta else 0.0)
            seen = [p[column][metric] for p in past if p.get(column, {}).get(metric) is not None]
            significant = abs(delta) > sigmas * pstdev(seen) if len(seen) >= 3 else abs(delta_pct) > FALLBACK_PCT
            diffs.append(
                {
                    "column": column,
                    "metric": metric,
                    "value_a": value_a,
                    "value_b": value_b,
                    "delta": round(delta, 4),
                    "delta_pct": round(delta_pct, 2),
                    "significant": significant,
                }
            )
    return diffs
