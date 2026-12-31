"""Great Expectations export — transform rules into ExpectationSuite JSON."""

from __future__ import annotations

from typing import Any

GX_TYPE_MAP: dict[str, str] = {
    "not_null": "expect_column_values_to_not_be_null",
    "unique": "expect_column_values_to_be_unique",
    "range": "expect_column_values_to_be_between",
    "pattern": "expect_column_values_to_match_regex",
    "cardinality": "expect_column_unique_value_count_to_be_between",
    "distribution": "expect_column_mean_to_be_between",
}


def _build_expectation(rule: dict[str, Any]) -> dict[str, Any] | None:
    rule_type = rule.get("rule_type", "")
    gx_type = GX_TYPE_MAP.get(rule_type)
    if gx_type is None:
        return None

    params = rule.get("parameters", {})
    column = params.get("column") or params.get("column_name")
    if not column:
        return None
    kwargs: dict[str, Any] = {"column": column}

    low = high = None
    if rule_type == "not_null" and params.get("threshold"):
        kwargs["mostly"] = round(1 - params["threshold"] / 100, 4)
    elif rule_type == "unique" and params.get("threshold", 100) < 100:
        kwargs["mostly"] = params["threshold"] / 100
    elif rule_type == "range":
        low, high = params.get("min"), params.get("max")
    elif rule_type == "pattern":
        regex = params.get("pattern") or params.get("regex")
        if not regex:
            return None
        kwargs["regex"] = regex
        kwargs["mostly"] = params.get("threshold", 100) / 100
    elif rule_type == "cardinality":
        if params.get("allowed_values"):
            gx_type = "expect_column_values_to_be_in_set"
            kwargs["value_set"] = params["allowed_values"]
        else:
            low = params.get("min", params.get("min_distinct"))
            high = params.get("max", params.get("max_distinct"))
    elif rule_type == "distribution":
        low, high = params.get("mean_min"), params.get("mean_max")
        if low is None and high is None:
            stddev_max = params.get("stddev_max", params.get("max_stddev"))
            if stddev_max is None:
                return None
            gx_type, high = "expect_column_stdev_to_be_between", stddev_max

    if low is not None:
        kwargs["min_value"] = low
    if high is not None:
        kwargs["max_value"] = high

    return {
        "expectation_type": gx_type,
        "kwargs": kwargs,
        "meta": {
            "datatrust_rule_id": str(rule.get("id", "")),
            "datatrust_rule_name": rule.get("name", ""),
            "severity": rule.get("severity", "medium"),
        },
    }


def export_rules_to_gx(rules: list[dict[str, Any]], suite_name: str = "datatrust_suite") -> dict[str, Any]:
    expectations = []
    for rule in rules:
        exp = _build_expectation(rule)
        if exp:
            expectations.append(exp)

    return {
        "data_asset_type": None,
        "expectation_suite_name": suite_name,
        "expectations": expectations,
        "ge_cloud_id": None,
        "meta": {
            "great_expectations_version": "0.18.0",
            "exported_from": "DataTrust Sentinel",
            "total_rules": len(rules),
            "exported_rules": len(expectations),
        },
    }
