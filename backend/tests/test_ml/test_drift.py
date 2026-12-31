import numpy as np
import pytest

from app.ml import drift

RNG = np.random.default_rng(3)
BASE = RNG.normal(0, 1, 2000)
SAME = RNG.normal(0, 1, 2000)
SHIFTED = RNG.normal(1.5, 1, 2000)


@pytest.mark.parametrize("test", [drift.compute_psi, drift.compute_ks, drift.compute_jsd])
def test_numeric_tests_separate_shift_from_noise(test):
    assert test(BASE, SAME).severity == drift.DriftSeverity.NONE
    assert test(BASE, SHIFTED).severity != drift.DriftSeverity.NONE


def test_chi_squared_on_category_counts():
    counts = np.array([500, 500])
    assert drift.compute_chi2(counts, counts).severity == drift.DriftSeverity.NONE
    assert drift.compute_chi2(counts, np.array([900, 100])).severity == drift.DriftSeverity.SIGNIFICANT


def test_profiles_are_compared_column_by_column():
    def profile(values, kinds):
        return {
            "columns": [
                {"column_name": "x", "quantiles": list(np.quantile(values, np.linspace(0, 1, 101)))},
                {"column_name": "k", "top_values": kinds, "row_count": 100, "unique_count": 2},
            ]
        }

    report = drift.detect_drift_from_profiles(profile(BASE, {"a": 50, "b": 50}), profile(SHIFTED, {"a": 95, "b": 5}))
    assert report.has_drift and report.summary["significant"] == 2
    assert drift.drift_report_to_dict(report) and drift.drift_to_metrics(report)
