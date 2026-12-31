"""Pre-built rule templates for common data quality checks."""

from __future__ import annotations

from typing import Any

RULE_TEMPLATES: list[dict[str, Any]] = [
    {
        "id": "email_validity",
        "name": "Email Validity",
        "description": "Check that column values match a standard email pattern",
        "rule_type": "pattern",
        "severity": "medium",
        "parameters": {
            "pattern": r"^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$",
            "threshold": 95.0,
        },
        "requires_column": True,
    },
    {
        "id": "phone_format",
        "name": "Phone Format",
        "description": "Check that column values match common phone number formats",
        "rule_type": "pattern",
        "severity": "low",
        "parameters": {
            "pattern": r"^\+?[1-9]\d{1,14}$",
            "threshold": 90.0,
        },
        "requires_column": True,
    },
    {
        "id": "date_range",
        "name": "Date Range",
        "description": "Check that date values fall within a reasonable range",
        "rule_type": "range",
        "severity": "medium",
        "parameters": {
            "min": "1900-01-01",
            "max": "2100-12-31",
        },
        "requires_column": True,
    },
    {
        "id": "positive_amount",
        "name": "Positive Amount",
        "description": "Check that numeric values are positive",
        "rule_type": "range",
        "severity": "high",
        "parameters": {
            "min": 0,
        },
        "requires_column": True,
    },
    {
        "id": "fk_exists",
        "name": "FK Exists",
        "description": "Check referential integrity — no orphan foreign keys",
        "rule_type": "referential",
        "severity": "high",
        "parameters": {},
        "requires_column": True,
        "extra_params": ["target_table", "target_column"],
    },
    {
        "id": "not_stale",
        "name": "Not Stale",
        "description": "Check that the data was updated within the SLA window",
        "rule_type": "freshness",
        "severity": "medium",
        "parameters": {
            "sla_hours": 24.0,
        },
        "requires_column": False,
    },
    {
        "id": "enum_values",
        "name": "Enum Values",
        "description": "Check values against an allowed list (or a distinct-count range if none is given)",
        "rule_type": "cardinality",
        "severity": "medium",
        "parameters": {
            "min": 2,
            "max": 50,
        },
        "requires_column": True,
    },
    {
        "id": "percentage_range",
        "name": "Percentage Range",
        "description": "Check that percentage values fall between 0 and 100",
        "rule_type": "range",
        "severity": "medium",
        "parameters": {
            "min": 0,
            "max": 100,
        },
        "requires_column": True,
    },
]


ALLOWED_OVERRIDES = {
    "column",
    "target_table",
    "target_column",
    "threshold",
    "sla_hours",
    "min",
    "max",
    "pattern",
    "allowed_values",
}


def list_templates() -> list[dict[str, Any]]:
    return RULE_TEMPLATES


def get_template(template_id: str) -> dict[str, Any] | None:
    for t in RULE_TEMPLATES:
        if t["id"] == template_id:
            return t
    return None


def create_rule_from_template(
    template_id: str,
    asset_id: str,
    column_name: str | None = None,
    overrides: dict[str, Any] | None = None,
) -> dict[str, Any] | None:
    template = get_template(template_id)
    if template is None:
        return None

    params = dict(template["parameters"])
    params.update({k: v for k, v in (overrides or {}).items() if k in ALLOWED_OVERRIDES})
    if column_name:
        params["column"] = column_name

    if template["requires_column"] and not params.get("column"):
        raise ValueError(f"Template '{template_id}' requires column_name")
    missing = [name for name in template.get("extra_params", []) if not params.get(name)]
    if missing:
        raise ValueError(f"Template '{template_id}' requires overrides: {', '.join(missing)}")

    return {
        "name": f"{template['name']} — {column_name or 'asset'}",
        "description": template["description"],
        "rule_type": template["rule_type"],
        "severity": template.get("severity", "medium"),
        "asset_id": asset_id,
        "parameters": params,
    }
