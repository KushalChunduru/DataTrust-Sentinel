"""Multi-channel alert dispatcher with retry and deduplication."""

from __future__ import annotations

import hashlib
import logging
from datetime import datetime, timezone
from typing import Any

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.alert import AlertChannel, AlertDelivery
from app.services.alert_service import send_email_alert, build_alert_email_html
from app.services.redis_client import get_redis

logger = logging.getLogger(__name__)

RETRY_DELAYS = [1, 4, 16]
DEDUP_TTL = 3600

SEVERITY_ROUTES: dict[str, list[str]] = {
    "critical": ["pagerduty", "slack", "teams", "email"],
    "warning": ["slack", "teams", "email"],
    "info": ["email"],
}


def _dedup_key(anomaly_id: str, channel_type: str) -> str:
    return f"dts:alert:dedup:{anomaly_id}:{channel_type}"


async def _is_duplicate(anomaly_id: str | None, channel_type: str) -> bool:
    if not anomaly_id:
        return False
    try:
        r = get_redis()
        key = _dedup_key(anomaly_id, channel_type)
        if await r.exists(key):
            return True
        await r.setex(key, DEDUP_TTL, "1")
    except Exception:
        pass
    return False


async def _send_slack(webhook_url: str, message: str, severity: str) -> bool:
    color = {"critical": "#dc2626", "warning": "#f59e0b"}.get(severity, "#3b82f6")
    payload = {
        "attachments": [
            {"color": color, "text": message, "footer": "DataTrust Sentinel"}
        ]
    }
    return await _post_webhook(webhook_url, payload)


async def _send_teams(webhook_url: str, message: str, severity: str) -> bool:
    payload = {
        "@type": "MessageCard",
        "@context": "http://schema.org/extensions",
        "themeColor": {"critical": "dc2626", "warning": "f59e0b"}.get(severity, "3b82f6"),
        "summary": "DataTrust Sentinel Alert",
        "sections": [{"activityTitle": "DataTrust Sentinel Alert", "text": message}],
    }
    return await _post_webhook(webhook_url, payload)


async def _send_pagerduty(routing_key: str, message: str, severity: str, dedup_key: str | None = None) -> bool:
    pd_severity = "critical" if severity == "critical" else "warning"
    payload = {
        "routing_key": routing_key,
        "event_action": "trigger",
        "dedup_key": dedup_key or hashlib.sha256(message.encode()).hexdigest()[:32],
        "payload": {
            "summary": message[:1024],
            "severity": pd_severity,
            "source": "datatrust-sentinel",
        },
    }
    return await _post_webhook("https://events.pagerduty.com/v2/enqueue", payload)


async def _post_webhook(url: str, payload: dict) -> bool:
    async with httpx.AsyncClient(timeout=30) as client:
        for attempt, delay in enumerate(RETRY_DELAYS):
            try:
                resp = await client.post(url, json=payload)
                if resp.status_code < 300:
                    return True
                logger.warning("Webhook %s returned %d (attempt %d)", url, resp.status_code, attempt + 1)
            except httpx.HTTPError as exc:
                logger.warning("Webhook %s failed (attempt %d): %s", url, attempt + 1, exc)
            if attempt < len(RETRY_DELAYS) - 1:
                import asyncio
                await asyncio.sleep(delay)
    return False


async def dispatch_alert(
    db: AsyncSession,
    severity: str,
    message: str,
    anomaly_id: str | None = None,
    asset_name: str | None = None,
    extra: dict[str, Any] | None = None,
) -> list[dict]:
    """Dispatch alert to channels based on severity routing."""
    channel_types = SEVERITY_ROUTES.get(severity, ["email"])
    result = await db.execute(
        select(AlertChannel).where(
            AlertChannel.enabled.is_(True),
            AlertChannel.channel_type.in_(channel_types),
        )
    )
    channels = list(result.scalars().all())
    deliveries: list[dict] = []

    for channel in channels:
        if await _is_duplicate(anomaly_id, channel.channel_type):
            logger.info("Dedup: suppressed %s alert for anomaly %s", channel.channel_type, anomaly_id)
            continue

        success = False
        error_msg: str | None = None
        config = channel.configuration or {}

        try:
            if channel.channel_type == "email":
                html = build_alert_email_html(asset_name or "Unknown", [{"metric_name": "alert", "actual_value": message, "threshold_operator": "—", "threshold_value": "—", "breached_at": datetime.now(timezone.utc).isoformat()}])
                recipients = config.get("recipients", [])
                if recipients:
                    success = await send_email_alert(recipients, f"[{severity.upper()}] DataTrust Sentinel Alert", html)
            elif channel.channel_type == "slack":
                url = config.get("webhook_url", "")
                if url:
                    success = await _send_slack(url, message, severity)
            elif channel.channel_type == "teams":
                url = config.get("webhook_url", "")
                if url:
                    success = await _send_teams(url, message, severity)
            elif channel.channel_type == "pagerduty":
                key = config.get("routing_key", "")
                if key:
                    success = await _send_pagerduty(key, message, severity, dedup_key=anomaly_id)
        except Exception as exc:
            error_msg = str(exc)
            logger.exception("Alert dispatch failed for channel %s", channel.name)

        delivery = AlertDelivery(
            channel_id=channel.id,
            status="sent" if success else "failed",
            attempts=len(RETRY_DELAYS),
            last_error=error_msg,
            sent_at=datetime.now(timezone.utc) if success else None,
        )
        db.add(delivery)
        deliveries.append({"channel": channel.name, "type": channel.channel_type, "success": success})

    await db.flush()
    return deliveries


async def send_test_notification(db: AsyncSession, channel_id: str) -> dict:
    """Send a test notification to a specific channel."""
    from uuid import UUID
    channel = await db.get(AlertChannel, UUID(channel_id))
    if not channel:
        return {"success": False, "error": "Channel not found"}

    config = channel.configuration or {}
    success = False
    error_msg: str | None = None
    test_msg = "This is a test alert from DataTrust Sentinel."

    try:
        if channel.channel_type == "email":
            recipients = config.get("recipients", [])
            if recipients:
                success = await send_email_alert(recipients, "[TEST] DataTrust Sentinel Alert", f"<p>{test_msg}</p>")
        elif channel.channel_type == "slack":
            success = await _send_slack(config.get("webhook_url", ""), test_msg, "info")
        elif channel.channel_type == "teams":
            success = await _send_teams(config.get("webhook_url", ""), test_msg, "info")
        elif channel.channel_type == "pagerduty":
            success = await _send_pagerduty(config.get("routing_key", ""), test_msg, "info")
    except Exception as exc:
        error_msg = str(exc)

    delivery = AlertDelivery(
        channel_id=channel.id,
        status="sent" if success else "failed",
        attempts=1,
        last_error=error_msg,
        sent_at=datetime.now(timezone.utc) if success else None,
    )
    db.add(delivery)
    await db.flush()
    return {"success": success, "error": error_msg}
