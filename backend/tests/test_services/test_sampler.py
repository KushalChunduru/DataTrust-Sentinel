import pandas as pd

from app.services.sampler import sample_for_profiling


def test_large_table_with_dates_is_sampled_by_month():
    frame = pd.DataFrame({"created_at": pd.date_range("2026-01-01", periods=3000, freq="D"), "v": range(3000)})
    sample, method = sample_for_profiling(frame, threshold=1000, size=300)
    assert method == "stratified" and list(sample.columns) == ["created_at", "v"]
    assert sample["created_at"].dt.to_period("M").nunique() == frame["created_at"].dt.to_period("M").nunique()


def test_large_table_without_dates_is_sampled_uniformly():
    sample, method = sample_for_profiling(pd.DataFrame({"v": range(3000)}), threshold=1000, size=300)
    assert (len(sample), method) == (300, "reservoir")
