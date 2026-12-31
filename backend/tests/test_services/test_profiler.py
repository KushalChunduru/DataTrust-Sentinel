import numpy as np
import pandas as pd
import pytest

from app.services.incremental_profiler import merge_profiles
from app.services.profile_comparator import compare_profiles
from app.services.profiler import infer_schema, profile_dataframe
from app.services.sampler import head_sample, reservoir_sample, sample_for_profiling, stratified_sample


def _column(profile: dict, name: str) -> dict:
    return next(c for c in profile["columns"] if c["column_name"] == name)


def test_statistics_are_accurate():
    frame = pd.DataFrame(
        {"x": [1.0, 2.0, 3.0, None], "kind": ["a", "a", "b", "b"], "email": ["p@x.io", "q@x.io", "r@x.io", "s@x.io"]}
    )
    profile = profile_dataframe(frame)
    x = _column(profile, "x")
    assert x["null_pct"] == 25.0
    assert x["mean"] == pytest.approx(2.0)
    assert x["stddev"] == pytest.approx(np.std([1, 2, 3], ddof=1))
    assert "p@x.io" not in str(profile), "raw values of free text columns must not be kept"
    assert [c["name"] for c in infer_schema(frame)] == ["x", "kind", "email"]


def test_sampling_methods():
    assert len(reservoir_sample(range(1000), 10)) == 10
    assert reservoir_sample(range(1000), 10) == reservoir_sample(range(1000), 10)
    frame = pd.DataFrame({"g": ["a"] * 90 + ["b"] * 10, "v": range(100)})
    assert set(stratified_sample(frame, "g", 20)["g"]) == {"a", "b"}
    assert len(head_sample(frame, 5)) == 5
    assert sample_for_profiling(frame, 1000, 10)[1] == "full"
    sampled, method = sample_for_profiling(frame, 50, 10)
    assert method == "reservoir" and len(sampled) == 10


def test_merged_and_compared_profiles():
    first = profile_dataframe(pd.DataFrame({"x": [1, 2, 3, 4]}))
    second = profile_dataframe(pd.DataFrame({"x": [100, None, 200, 300]}))
    merged = _column(merge_profiles(first, second), "x")
    assert merged["null_count"] == 1
    assert float(merged["max"]) == 300
    changed = compare_profiles(first, second)
    assert any(d["column"] == "x" and d["metric"] == "mean" for d in changed)
