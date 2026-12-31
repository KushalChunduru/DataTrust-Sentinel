"""Statistical profiling service for datasets.

Runs column-level profiling using pandas: row count, null %, unique %,
min/max/mean/median/stddev per numeric column, schema inference.
"""

from __future__ import annotations

import logging
import math
from datetime import UTC, datetime
from typing import Any

import pandas as pd

from app.services.classifier import VALUE_PATTERNS, detect_from_name

logger = logging.getLogger(__name__)

QUANTILE_POINTS = 101
MAX_CATEGORIES = 50


def profile_dataframe(df: pd.DataFrame) -> dict[str, Any]:
    """Profile a DataFrame into aggregate statistics. Individual records are never kept."""
    row_count = len(df)
    column_profiles = []

    for col in df.columns:
        series = df[col]
        profile: dict[str, Any] = {
            "column_name": col,
            "data_type": str(series.dtype),
            "row_count": row_count,
            "null_count": int(series.isna().sum()),
            "null_pct": round(float(series.isna().mean()) * 100, 2),
            "unique_count": int(series.nunique()),
            "unique_pct": round(float(series.nunique() / max(row_count, 1)) * 100, 2),
            "logical_type": logical_type(series),
        }

        if pd.api.types.is_numeric_dtype(series):
            desc = series.describe()
            profile.update(
                {
                    "min": _safe_float(desc.get("min")),
                    "max": _safe_float(desc.get("max")),
                    "mean": _safe_float(desc.get("mean")),
                    "median": _safe_float(series.median()),
                    "stddev": _safe_float(desc.get("std")),
                    "p25": _safe_float(desc.get("25%")),
                    "p75": _safe_float(desc.get("75%")),
                    "quantiles": _quantiles(series),
                }
            )

        if pd.api.types.is_string_dtype(series) or pd.api.types.is_object_dtype(series):
            non_null = series.dropna()
            if len(non_null) > 0:
                lengths = non_null.astype(str).str.len()
                profile.update(
                    {
                        "min_length": int(lengths.min()),
                        "max_length": int(lengths.max()),
                        "avg_length": round(float(lengths.mean()), 2),
                    }
                )
                if _is_category(col, non_null):
                    top_values = non_null.value_counts().head(MAX_CATEGORIES).to_dict()
                    profile["top_values"] = {str(k): int(v) for k, v in top_values.items()}

        column_profiles.append(profile)

    return {
        "row_count": row_count,
        "column_count": len(df.columns),
        "columns": column_profiles,
        "profiled_at": datetime.now(UTC).isoformat(),
    }


def logical_type(series: pd.Series) -> str:
    """Type that stays stable when nulls appear (pandas turns nullable integers into floats)."""
    non_null = series.dropna()
    if non_null.empty:
        return "unknown"
    if pd.api.types.is_float_dtype(series) and (non_null % 1 == 0).all():
        return "bigint"
    return _map_dtype(series.dtype)


def _quantiles(series: pd.Series) -> list[float]:
    """Evenly spaced quantiles: the shape of the distribution, kept for drift comparisons."""
    values = series.dropna().astype(float)
    values = values[values.map(math.isfinite)]
    if values.empty:
        return []
    points = min(QUANTILE_POINTS, max(11, len(values) // 2))
    return [round(float(v), 6) for v in values.quantile([i / (points - 1) for i in range(points)])]


def _is_category(column: Any, non_null: pd.Series) -> bool:
    """Value counts are kept only for enumerations, never for identifiers or personal data."""
    distinct = non_null.nunique()
    if distinct > MAX_CATEGORIES or distinct > len(non_null) * 0.5:
        return False
    if detect_from_name(str(column)):
        return False
    text = non_null.astype(str)
    return not any(text.str.match(pattern).any() for pattern in VALUE_PATTERNS.values())


def infer_schema(df: pd.DataFrame) -> list[dict[str, Any]]:
    """Infer schema from a DataFrame."""
    schema = []
    for i, col in enumerate(df.columns):
        series = df[col]
        schema.append(
            {
                "name": col,
                "data_type": _map_dtype(series.dtype),
                "ordinal_position": i + 1,
                "is_nullable": bool(series.isna().any()),
            }
        )
    return schema


def _safe_float(val: Any) -> float | None:
    if val is None or pd.isna(val):
        return None
    return round(float(val), 6)


def _map_dtype(dtype: Any) -> str:
    dtype_str = str(dtype)
    mapping = {
        "int64": "bigint",
        "int32": "integer",
        "float64": "double precision",
        "float32": "real",
        "bool": "boolean",
        "datetime64[ns]": "timestamp",
        "object": "text",
        "string": "text",
    }
    return mapping.get(dtype_str, "text")
