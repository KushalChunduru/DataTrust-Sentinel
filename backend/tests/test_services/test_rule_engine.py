from datetime import UTC, datetime, timedelta

import pandas as pd
import pytest

from app.services.data_access import FileSource
from app.services.profiler import profile_dataframe
from app.services.rule_engine import compute_dimension_scores, execute_rule, get_executor, is_safe_select

FRAME = pd.DataFrame(
    {
        "id": [1, 2, 3, 4],
        "amount": [10, 20, 30, 40],
        "status": ["a", "b", "a", None],
        "email": ["a@x.io", "bad", "c@x.io", "d@x.io"],
    }
)


@pytest.fixture
def source(tmp_path):
    path = tmp_path / "t.csv"
    FRAME.to_csv(path, index=False)
    return FileSource(path, "t")


@pytest.mark.parametrize(
    "rule_type,params,expected",
    [
        ("not_null", {"column": "id"}, "pass"),
        ("not_null", {"column": "status"}, "fail"),
        ("unique", {"column": "id"}, "pass"),
        ("unique", {"column": "status"}, "fail"),
        ("range", {"column": "amount", "min": 0, "max": 100}, "pass"),
        ("range", {"column": "amount", "max": 25}, "fail"),
        ("pattern", {"column": "email", "regex": "^[^@]+@[^@]+$"}, "fail"),
        ("cardinality", {"column": "status", "max_distinct": 5}, "pass"),
        ("distribution", {"column": "amount", "mean_min": 0, "mean_max": 10}, "fail"),
        ("custom_sql", {"sql": "SELECT COUNT(*) FROM t WHERE amount < 0"}, "pass"),
        ("not_null", {"column": "missing"}, "error"),
        ("not_null", {}, "error"),
    ],
)
async def test_executors(source, rule_type, params, expected):
    result = await execute_rule(rule_type, params, profile_dataframe(FRAME), source)
    assert result.status == expected, result


async def test_freshness_and_schema():
    old = {"data_updated_at": (datetime.now(UTC) - timedelta(days=3)).isoformat()}
    result = await execute_rule("freshness", {"max_age_hours": 24}, profile_dataframe(FRAME), None, old)
    assert result.status in ("fail", "error")
    schema = await execute_rule(
        "schema", {"expected_columns": [{"name": "id"}, {"name": "gone"}]}, profile_dataframe(FRAME)
    )
    assert schema.status == "fail"


def test_unknown_type_and_dimension_scores():
    with pytest.raises(ValueError):
        get_executor("nope")
    scores = compute_dimension_scores([("not_null", "pass"), ("not_null", "fail"), ("unique", "error")])
    assert scores == {"completeness": 50.0}


@pytest.mark.parametrize(
    "query,safe",
    [
        ("SELECT 1", True),
        ("SELECT 'drop table' AS note", True),
        ("DELETE FROM t", False),
        ("SELECT 1; DROP TABLE t", False),
        ("SELECT pg_sleep(10)", False),
        ("SELECT * INTO backup FROM t", False),
    ],
)
def test_only_single_read_only_selects_are_allowed(query, safe):
    assert is_safe_select(query) is safe
