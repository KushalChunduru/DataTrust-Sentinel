"""Alert service: checks thresholds and sends email alerts via SMTP."""

from __future__ import annotations

import html
import logging
from datetime import UTC, datetime
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from typing import Any

import aiosmtplib

from app.config import settings

logger = logging.getLogger(__name__)


async def send_email_alert(
    to_addresses: list[str],
    subject: str,
    body_html: str,
) -> bool:
    """Send an email alert via SMTP."""
    msg = MIMEMultipart("alternative")
    msg["From"] = settings.SMTP_FROM
    msg["To"] = ", ".join(to_addresses)
    msg["Subject"] = subject
    msg.attach(MIMEText(body_html, "html"))

    try:
        await aiosmtplib.send(
            msg,
            hostname=settings.SMTP_HOST,
            port=settings.SMTP_PORT,
            username=settings.SMTP_USER or None,
            password=settings.SMTP_PASSWORD or None,
            use_tls=settings.SMTP_TLS,
        )
        logger.info("Alert email sent to %s: %s", to_addresses, subject)
        return True
    except Exception:
        logger.exception("Failed to send alert email to %s", to_addresses)
        return False


def check_threshold_breach(
    metric_name: str,
    value: float,
    thresholds: dict[str, Any],
) -> dict | None:
    """Check if a metric value breaches configured thresholds.

    thresholds example: {"operator": "gt", "value": 10.0}
    operators: gt, gte, lt, lte, eq, pct_drop

    Returns breach details dict or None if no breach.
    """
    op = thresholds.get("operator", "gt")
    threshold_val = thresholds.get("value", 0)

    breached = False
    if (
        op == "gt"
        and value > threshold_val
        or op == "gte"
        and value >= threshold_val
        or op == "lt"
        and value < threshold_val
        or op == "lte"
        and value <= threshold_val
        or op == "eq"
        and value == threshold_val
    ):
        breached = True
    elif op == "pct_drop":
        baseline = thresholds.get("baseline", 0)
        if baseline > 0:
            drop_pct = ((baseline - value) / baseline) * 100
            if drop_pct > threshold_val:
                breached = True

    if breached:
        return {
            "metric_name": metric_name,
            "actual_value": value,
            "threshold_operator": op,
            "threshold_value": threshold_val,
            "breached_at": datetime.now(UTC).isoformat(),
        }
    return None


def build_alert_email_html(
    asset_name: str,
    breaches: list[dict],
) -> str:
    rows = ""
    for b in breaches:
        rows += f"""
        <tr>
            <td>{html.escape(str(b["metric_name"]))}</td>
            <td>{html.escape(str(b["actual_value"]))}</td>
            <td>{html.escape(str(b["threshold_operator"]))} {html.escape(str(b["threshold_value"]))}</td>
            <td>{html.escape(str(b["breached_at"]))}</td>
        </tr>"""

    return f"""<!DOCTYPE html>
<html>
<head><style>
    body {{ font-family: system-ui, sans-serif; color: #1a1a2e; }}
    h2 {{ color: #ef4444; }}
    table {{ border-collapse: collapse; width: 100%; }}
    th, td {{ border: 1px solid #e2e8f0; padding: 8px; text-align: left; }}
    th {{ background: #fef2f2; }}
</style></head>
<body>
    <h2>DataTrust Sentinel Alert</h2>
    <p>Threshold breach detected on asset: <strong>{html.escape(asset_name)}</strong></p>
    <table>
        <tr><th>Metric</th><th>Value</th><th>Threshold</th><th>Detected At</th></tr>
        {rows}
    </table>
    <p style="color: #64748b; font-size: 0.875rem;">
        This is an automated alert from DataTrust Sentinel.
    </p>
</body>
</html>"""
