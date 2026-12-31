"""Request and response examples for the OpenAPI document.

Each example is assembled from the schema and realistic values per field name, so a new field
gets one without further work. Hand-written examples on a model take precedence.
"""

from __future__ import annotations

from typing import Any

from fastapi import FastAPI

_ID = "3fa85f64-5717-4562-b3fc-2c963f66afa6"
_TIME = "2026-01-15T10:00:00Z"

# field name -> value
VALUES: dict[str, Any] = {
    "access_token": "eyJhbGciOiJIUzI1NiJ9.access.signature",
    "accuracy": 0.2,
    "action": "POST /api/v1/rules",
    "alert_channel_ids": [_ID],
    "asset_type": "table",
    "assigned_to": _ID,
    "category": "PII",
    "channel_type": "slack",
    "column_name": "email",
    "completeness": 0.2,
    "configuration": {"webhook_url": "https://hooks.example.com/services/T000"},
    "confidence": 0.95,
    "connection_params": {"host": "db.internal", "database": "sales", "password_env": "DTS_SOURCE_SALES_PASSWORD"},
    "consistency": 0.15,
    "cron_expression": "0 * * * *",
    "data_type": "text",
    "description": "Orders placed through the web shop",
    "detected_type": "email",
    "display_name": "Sarah Chen",
    "domain": "Finance",
    "email": "sarah.chen@example.com",
    "escalation_chain": {"first": "data-team@example.com", "second": "head-of-data@example.com"},
    "event_type": "incident.created",
    "event_types": ["INCIDENT_CREATED"],
    "format": "pdf",
    "freshness_status": "fresh",
    "fully_qualified_name": "prod.public.orders",
    "handling_requirements": {"GDPR": ["Encrypt at rest", "Record lawful basis"]},
    "health_status": "healthy",
    "job_type": "profile",
    "label": "PII",
    "metric_name": "row_count",
    "monitor_type": "profile",
    "name": "Sales warehouse",
    "overrides": {"severity": "high"},
    "owner": "data-team@example.com",
    "parameters": {"column": "email", "threshold": 0},
    "password": "a-long-passphrase",
    "refresh_token": "eyJhbGciOiJIUzI1NiJ9.refresh.signature",
    "regulation": "GDPR",
    "regulations": ["GDPR", "DPDP"],
    "report_type": "trust_score",
    "resolution_notes": "Upstream load re-run",
    "role": "analyst",
    "rule_type": "not_null",
    "secret": "at-least-16-characters",
    "sensitivity_label": "Confidential",
    "sensitivity_level": "Confidential",
    "severity": "high",
    "severity_filter": ["critical", "high"],
    "source_type": "postgresql",
    "status": "open",
    "tags": ["finance"],
    "template_id": "EMAIL_VALIDITY",
    "timeliness": 0.15,
    "title": "Orders feed is stale",
    "token_type": "bearer",
    "uniqueness": 0.15,
    "url": "https://example.com/hooks/datatrust",
    "validity": 0.15,
}
# endpoints whose response has no named schema
RESPONSES: dict[tuple[str, str], Any] = {
    ("get", "/api/v1/health"): {"status": "ok", "timestamp": _TIME},
    ("get", "/api/v1/health/ready"): {"status": "healthy", "checks": {"db": "ok", "redis": "ok", "scheduler": "ok"}},
    ("get", "/api/v1/assets/{asset_id}/profile/latest"): {"asset_id": _ID, "profile": {"row_count": 1000}},
    ("get", "/api/v1/assets/{asset_id}/profile/baseline"): {"asset_id": _ID, "profile": {"row_count": 950}},
    ("get", "/api/v1/assets/{asset_id}/drift"): {"asset_id": _ID, "has_drift": False, "columns": []},
    ("get", "/api/v1/assets/{asset_id}/schema-changes"): {"items": [], "next_cursor": None, "has_more": False},
    ("post", "/api/v1/assets/{asset_id}/schema-changes/{event_id}/acknowledge"): {"id": _ID, "acknowledged_at": _TIME},
    ("get", "/api/v1/profiling/compare"): {"asset_id": _ID, "differences": []},
    ("post", "/api/v1/profiling/compare"): {"asset_id": _ID, "differences": []},
    ("get", "/api/v1/rules/export/gx"): {"expectation_suite_name": "prod.public.orders", "expectations": []},
    ("get", "/api/v1/rules/templates"): [{"name": "EMAIL_VALIDITY", "type": "pattern"}],
    ("post", "/api/v1/rules/{rule_id}/execute"): {"status": "pass", "actual_value": "0", "expected_value": "0"},
    ("get", "/api/v1/anomalies/ml/performance"): {"precision": 0.92, "recall": 0.9, "false_positive_rate": 0.08},
    ("get", "/api/v1/ml/performance"): {"precision": 0.92, "recall": 0.9, "false_positive_rate": 0.08},
    ("get", "/api/v1/incidents/dashboard/slo"): {"slo_summary": {"high": {"open": 2, "resolved": 5}}},
    ("get", "/api/v1/reports/preview/{asset_id}"): {"asset_id": _ID, "html": "<h1>Trust report</h1>"},
    ("get", "/api/v1/reports/{report_id}/download"): "(binary report file)",
    ("post", "/api/v1/alerts/channels/{channel_id}/test"): {"message": "Test notification sent successfully"},
    ("post", "/api/v1/scheduler/jobs/{job_id}/trigger"): {"run_id": _ID, "status": "queued"},
    ("post", "/api/v1/upload/csv"): {"asset_id": _ID, "source_id": _ID, "row_count": 1000},
    ("post", "/api/v1/users/logout"): {"message": "Logged out"},
}


def example_for(name: str, schema: dict[str, Any], components: dict[str, Any], seen: frozenset[str]) -> Any:
    """An example value for one schema node, called ``name`` in its parent."""
    if "$ref" in schema:
        model = schema["$ref"].rsplit("/", 1)[-1]
        return None if model in seen else object_example(model, components, seen)
    if "anyOf" in schema:
        options = [o for o in schema["anyOf"] if o.get("type") != "null"]
        return example_for(name, options[0], components, seen) if options else None
    kind = schema.get("type")
    if kind == "array":
        if name in VALUES:
            return VALUES[name]
        item = example_for(name.rstrip("s"), schema.get("items", {}), components, seen)
        return [] if item is None else [item]
    if name in VALUES:
        return VALUES[name]
    if "enum" in schema:
        return schema["enum"][0]
    if schema.get("format") == "uuid" or name.endswith("_id") or name == "id":
        return _ID
    if schema.get("format") == "date-time" or name.endswith("_at"):
        return _TIME
    if kind == "integer":
        return max(schema.get("minimum", 1), 1)
    if kind == "number":
        return 24.0 if "hours" in name else min(schema.get("maximum", 95.0), 95.0)
    if kind == "boolean":
        return True
    if kind == "object":
        return {}
    return name.replace("_", " ")


def object_example(model: str, components: dict[str, Any], seen: frozenset[str] = frozenset()) -> Any:
    schema = components[model]
    if schema.get("examples"):
        return schema["examples"][0]
    if "properties" not in schema:
        return example_for(model, schema, components, seen)
    return {name: example_for(name, field, components, seen | {model}) for name, field in schema["properties"].items()}


def install_examples(app: FastAPI) -> None:
    generate = app.openapi

    def openapi() -> dict[str, Any]:
        if app.openapi_schema:
            return app.openapi_schema
        document = generate()
        components = document["components"]["schemas"]
        for path, operations in document["paths"].items():
            for method, operation in operations.items():
                body = operation.get("requestBody", {}).get("content", {}).get("application/json")
                if body:
                    body["example"] = example_for("body", body["schema"], components, frozenset())
                for code, response in operation["responses"].items():
                    content = response.get("content", {}).get("application/json")
                    if code.startswith("2") and content:
                        content["example"] = RESPONSES.get(
                            (method, path), example_for("response", content["schema"], components, frozenset())
                        )
        return document

    app.openapi = openapi  # type: ignore[method-assign]
