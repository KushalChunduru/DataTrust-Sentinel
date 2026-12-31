import pytest

from app.services.trust_score import DEFAULT_WEIGHTS, compute_trust_score


def test_weighted_average():
    metrics = dict.fromkeys(DEFAULT_WEIGHTS, 80.0)
    assert compute_trust_score(metrics)["overall_score"] == 80.0


@pytest.mark.parametrize("value", [0.0, 100.0])
def test_boundaries(value):
    assert compute_trust_score(dict.fromkeys(DEFAULT_WEIGHTS, value))["overall_score"] == value


def test_missing_dimensions_count_as_zero():
    assert compute_trust_score({"accuracy": 100})["overall_score"] == pytest.approx(20.0)
