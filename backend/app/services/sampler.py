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


def sample_for_profiling(
    df: pd.DataFrame, threshold: int = LARGE_TABLE_ROWS, size: int = DEFAULT_SAMPLE_SIZE
) -> tuple[pd.DataFrame, str]:
    """Return the frame to profile and the method that produced it."""
    if len(df) <= threshold:
        return df, "full"
    return df.sample(n=size, random_state=42), "reservoir"
