import pytest

from app.services import trust_score as ts


def test_weights_are_normalised_and_scores_clamped():
    result = ts.compute_trust_score({"accuracy": 150, "completeness": -5}, {"accuracy": 3, "completeness": 1})
    assert result["overall_score"] == 75.0
    assert result["health_status"] == "warning" or result["health_status"].lower() == "warning"


@pytest.mark.parametrize(
    "fn,value,expected",
    [
        (ts.compute_completeness, 10, 90),
        (ts.compute_uniqueness, 120, 0),
        (ts.compute_validity, 0, 100),
    ],
)
def test_dimension_functions(fn, value, expected):
    assert fn(value) == expected


def test_timeliness_decays_after_the_sla():
    assert ts.compute_timeliness(1, 24) == 100
    assert ts.compute_timeliness(1000, 24) < 100
