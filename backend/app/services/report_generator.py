"""Report generation service.

Generates HTML/PDF reports with trust score trends, anomaly summary,
rule pass/fail stats, and profiling statistics.
"""

from __future__ import annotations

import html
import json
import logging
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from jinja2 import Environment, FileSystemLoader

logger = logging.getLogger(__name__)

TEMPLATE_DIR = Path(__file__).parent.parent / "templates"


def generate_report_html(data: dict[str, Any]) -> str:
    """Generate an HTML report from structured data."""
    env = Environment(loader=FileSystemLoader(str(TEMPLATE_DIR)), autoescape=True)

    try:
        template = env.get_template("report.html")
    except Exception:
        return _fallback_html_report(data)

    return template.render(**data)


def generate_report_json(data: dict[str, Any]) -> str:
    """Generate a JSON report."""
    report = {
        "report_id": str(uuid.uuid4()),
        "generated_at": datetime.now(UTC).isoformat(),
        **data,
    }
    return json.dumps(report, indent=2, default=str)


def generate_report_pdf(data: dict[str, Any]) -> bytes:
    """Generate a PDF report from HTML."""
    html = generate_report_html(data)
    try:
        from weasyprint import HTML

        return bytes(HTML(string=html).write_pdf())
    except (ImportError, OSError):  # OSError: the native Pango/Cairo libraries are missing
        logger.warning("weasyprint is unavailable, returning HTML as bytes")
        return html.encode("utf-8")


def build_report_data(
    asset_name: str,
    trust_score: dict | None = None,
    profiling_stats: dict | None = None,
    validation_summary: dict | None = None,
    anomaly_summary: dict | None = None,
    incident_summary: dict | None = None,
) -> dict[str, Any]:
    return {
        "asset_name": asset_name,
        "generated_at": datetime.now(UTC).isoformat(),
        "trust_score": trust_score,
        "profiling_stats": profiling_stats,
        "validation_summary": validation_summary or {"total": 0, "passed": 0, "failed": 0},
        "anomaly_summary": anomaly_summary or {"total": 0, "open": 0, "acknowledged": 0, "resolved": 0},
        "incident_summary": incident_summary or {"total": 0, "open": 0, "resolved": 0},
    }


def _fallback_html_report(data: dict[str, Any]) -> str:
    trust = data.get("trust_score") or {}
    score = trust.get("overall_score", "N/A")
    status = trust.get("health_status", "unknown")
    asset = html.escape(str(data.get("asset_name", "Unknown")))
    generated = data.get("generated_at", "")

    validation = data.get("validation_summary", {})
    anomaly = data.get("anomaly_summary", {})

    dimensions_html = ""
    for dim in trust.get("dimensions", []):
        dimensions_html += f"""
        <tr>
            <td>{html.escape(dim["dimension"].title())}</td>
            <td>{dim["score"]}</td>
            <td>{dim["weight"]}</td>
        </tr>"""

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <title>DataTrust Sentinel Report — {asset}</title>
    <style>
        body {{ font-family: system-ui, sans-serif; max-width: 900px; margin: 2rem auto; padding: 0 1rem; color: #1a1a2e; }}
        h1 {{ color: #16213e; border-bottom: 3px solid #0f3460; padding-bottom: 0.5rem; }}
        h2 {{ color: #0f3460; margin-top: 2rem; }}
        .score {{ font-size: 3rem; font-weight: 700; }}
        .healthy {{ color: #22c55e; }}
        .warning {{ color: #f59e0b; }}
        .critical {{ color: #ef4444; }}
        table {{ border-collapse: collapse; width: 100%; margin: 1rem 0; }}
        th, td {{ border: 1px solid #e2e8f0; padding: 0.75rem; text-align: left; }}
        th {{ background: #f1f5f9; font-weight: 600; }}
        .meta {{ color: #64748b; font-size: 0.875rem; }}
    </style>
</head>
<body>
    <h1>DataTrust Sentinel — Quality Report</h1>
    <p class="meta">Asset: <strong>{asset}</strong> | Generated: {generated}</p>

    <h2>Trust Score</h2>
    <p class="score {status}">{score}</p>
    <p>Health Status: <strong>{status.title()}</strong></p>

    <h3>Dimension Breakdown</h3>
    <table>
        <tr><th>Dimension</th><th>Score</th><th>Weight</th></tr>
        {dimensions_html}
    </table>

    <h2>Validation Summary</h2>
    <table>
        <tr><th>Total Rules</th><th>Passed</th><th>Failed</th></tr>
        <tr><td>{validation.get("total", 0)}</td><td>{validation.get("passed", 0)}</td><td>{validation.get("failed", 0)}</td></tr>
    </table>

    <h2>Anomaly Summary</h2>
    <table>
        <tr><th>Total</th><th>Open</th><th>Acknowledged</th><th>Resolved</th></tr>
        <tr><td>{anomaly.get("total", 0)}</td><td>{anomaly.get("open", 0)}</td><td>{anomaly.get("acknowledged", 0)}</td><td>{anomaly.get("resolved", 0)}</td></tr>
    </table>
</body>
</html>"""
