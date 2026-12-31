"""Sampling strategies for profiling tables too large to read in full."""

from __future__ import annotations

import random
from collections.abc import Iterable
from typing import Any

import pandas as pd

LARGE_TABLE_ROWS = 1_000_000
DEFAULT_SAMPLE_SIZE = 100_000


def reservoir_sample(rows: Iterable[Any], size: int = DEFAULT_SAMPLE_SIZE, seed: int = 42) -> list[Any]:
    """Uniform random sample of a stream of unknown length (Algorithm R)."""
    rng = random.Random(seed)
    sample: list[Any] = []
    for index, row in enumerate(rows):
        if index < size:
            sample.append(row)
        else:
            slot = rng.randint(0, index)
            if slot < size:
                sample[slot] = row
    return sample


def stratified_sample(df: pd.DataFrame, column: str, size: int = DEFAULT_SAMPLE_SIZE, seed: int = 42) -> pd.DataFrame:
    """Sample each value of ``column`` in proportion to its share, keeping rare strata."""
    if len(df) <= size:
        return df
    fraction = size / len(df)
    parts = [
        group.sample(n=max(1, round(len(group) * fraction)), random_state=seed)
        for _, group in df.groupby(column, dropna=False)
    ]
    return pd.concat(parts)


def head_sample(df: pd.DataFrame, size: int = DEFAULT_SAMPLE_SIZE) -> pd.DataFrame:
    """First rows only; good enough for schema detection, biased for statistics."""
    return df.head(size)


def date_stratum(df: pd.DataFrame) -> pd.Series | None:
    """Month of the first date column, to stratify on, or None if there is no usable one."""
    for name in df.columns:
        series = df[name]
        if not pd.api.types.is_datetime64_any_dtype(series):
            if not str(name).lower().endswith(("_at", "_date", "date")) or pd.api.types.is_numeric_dtype(series):
                continue
            series = pd.to_datetime(series, errors="coerce", utc=True, format="ISO8601")
            if series.notna().mean() < 0.9:
                continue
        months = series.dt.year * 100 + series.dt.month
        if 1 < months.nunique() <= 240:
            return months
    return None


def sample_for_profiling(
    df: pd.DataFrame, threshold: int = LARGE_TABLE_ROWS, size: int = DEFAULT_SAMPLE_SIZE
) -> tuple[pd.DataFrame, str]:
    """Return the frame to profile and the method that produced it."""
    if len(df) <= threshold:
        return df, "full"
    months = date_stratum(df)
    if months is not None:
        sample = stratified_sample(df.assign(_stratum=months), "_stratum", size)
        return sample.drop(columns="_stratum"), "stratified"
    return df.sample(n=size, random_state=42), "reservoir"
