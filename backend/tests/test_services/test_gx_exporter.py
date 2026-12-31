import json

from app.services.gx_exporter import export_rules_to_gx


def _rule(rule_type, **parameters):
    return {"id": "1", "name": rule_type, "rule_type": rule_type, "severity": "high", "parameters": parameters}


def test_rules_map_to_expectations():
    suite = export_rules_to_gx(
        [
            _rule("not_null", column="a", threshold=5),
            _rule("unique", column="a"),
            _rule("range", column="a", min=1, max=9),
            _rule("pattern", column="a", regex="x+"),
            _rule("cardinality", column="a", allowed_values=["y"]),
            _rule("distribution", column="a", max_stddev=3),
            _rule("custom_sql", sql="SELECT 1"),
            _rule("pattern", column="a"),
        ]
    )
    kinds = [e["expectation_type"] for e in suite["expectations"]]
    assert kinds[0] == "expect_column_values_to_not_be_null"
    assert "expect_column_values_to_be_in_set" in kinds
    assert suite["expectations"][0]["kwargs"]["mostly"] == 0.95
    assert suite["meta"]["exported_rules"] == len(kinds) == 6
    json.dumps(suite)
