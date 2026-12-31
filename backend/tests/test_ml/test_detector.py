"""SRS FR-ML-01: an injected 3 sigma spike is found with at most 5% false positives over 90 days."""

import numpy as np
import pytest

from app.ml.detector import AnomalyDetector
from app.ml.models.statistical import Severity

SPIKE_DAY = 75


def _series(seed: int) -> np.ndarray:
    rng = np.random.default_rng(seed)
    values = 100 + rng.normal(0, 2, 90)
    values[SPIKE_DAY] = 100 + 6 * 2  # well beyond 3 sigma
    return values


@pytest.mark.parametrize("seed", range(10))
def test_spike_detected_with_few_false_positives(seed):
    run = AnomalyDetector().detect({"row_count": _series(seed)})
    labels = run.results["row_count"].labels
    assert labels[SPIKE_DAY] != Severity.NORMAL, run.model_selection.justification
    false_positives = sum(1 for i, label in enumerate(labels) if i != SPIKE_DAY and label != Severity.NORMAL)
    assert false_positives / 89 <= 0.05, (false_positives, run.model_selection.justification)


def test_no_metrics_is_an_error():
    with pytest.raises(ValueError):
        AnomalyDetector().detect({})
