"""Multi-channel alert dispatcher with retry and deduplication."""

from __future__ import annotations

import asyncio
import hashlib
import html
import logging
import uuid
from datetime import UTC, datetime

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models.alert import AlertChannel, AlertDelivery
from app.services.alert_service import send_email_alert
from app.services.event_bus import EventType, emit
from app.services.redis_client import get_redis

logger = logging.getLogger(__name__)

RETRY_DELAYS = [1, 4, 16]
DIGEST_PREFIX = "dts:alert:digest:"

SEVERITY_ROUTES: dict[str, list[str]] = {
    "critical": ["pagerduty", "slack", "teams", "email"],
    "warning": ["slack", "teams", "email"],
    "info": ["email"],
}


def _dedup_key(anomaly_id: str, channel_type: str) -> str:
    return f"dts:alert:dedup:{anomaly_id}:{channel_type}"


async def _is_duplicate(anomaly_id: str | None, channel_type: str) -> bool:
    if not anomaly_id or not settings.ALERT_DEDUP_SECONDS:
        return False
    try:
        r = get_redis()
        key = _dedup_key(anomaly_id, channel_type)
        if await r.exists(key):
            return True
        await r.setex(key, settings.ALERT_DEDUP_SECONDS or 1, "1")
    except Exception:
        pass
    return False


async def _send_slack(webhook_url: str, message: str, severity: str) -> bool:
    color = {"critical": "#dc2626", "warning": "#f59e0b"}.get(severity, "#3b82f6")
    payload = {"attachments": [{"color": color, "text": message, "footer": "DataTrust Sentinel"}]}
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
                logger.warning("Alert webhook returned %d (attempt %d)", resp.status_code, attempt + 1)
            except httpx.HTTPError as exc:
                logger.warning("Alert webhook failed (attempt %d): %s", attempt + 1, type(exc).__name__)
            if attempt < len(RETRY_DELAYS) - 1:
                await asyncio.sleep(delay)
    return False


def route_for(severity: str) -> str:
    """Collapse the platform's severities onto the three routing levels."""
    if severity == "critical":
        return "critical"
    return "info" if severity in ("info", "low") else "warning"


async def _send(channel: AlertChannel, message: str, severity: str, subject: str, dedup_key: str | None) -> bool:
    config = channel.configuration or {}
    if channel.channel_type == "email":
        recipients = config.get("recipients") or config.get("to") or []
        body = f"<h3>{html.escape(subject)}</h3><p>{html.escape(message)}</p>"
        return bool(recipients) and await send_email_alert(recipients, subject, body)
    if channel.channel_type == "slack":
        url = str(config.get("webhook_url") or "")
        return bool(url) and await _send_slack(url, message, severity)
    if channel.channel_type == "teams":
        url = str(config.get("webhook_url") or "")
        return bool(url) and await _send_teams(url, message, severity)
    if channel.channel_type == "pagerduty":
        key = str(config.get("routing_key") or "")
        return bool(key) and await _send_pagerduty(key, message, severity, dedup_key=dedup_key)
    return False


# Used when Redis is unavailable.
_local_digest: dict[str, list[str]] = {}


async def _buffer_for_digest(channel_id: str, message: str) -> None:
    try:
        await get_redis().rpush(DIGEST_PREFIX + channel_id, message)  # type: ignore[misc]
    except Exception:
        _local_digest.setdefault(channel_id, []).append(message)


async def _take_digest(channel_id: str) -> list[str]:
    messages = _local_digest.pop(channel_id, [])
    try:
        redis = get_redis()
        key = DIGEST_PREFIX + channel_id
        messages += await redis.lrange(key, 0, -1)  # type: ignore[misc]
        await redis.delete(key)
    except Exception:
        pass
    return messages


async def dispatch_alert(
    db: AsyncSession,
    severity: str,
    message: str,
    anomaly_id: str | None = None,
    asset_name: str | None = None,
    incident_id: str | None = None,
    org_id: uuid.UUID | None = None,
) -> list[dict]:
    """Route an alert by severity, suppress repeats, batch low severity and record every outcome."""
    level = route_for(severity)
    query = select(AlertChannel).where(
        AlertChannel.enabled.is_(True),
        AlertChannel.channel_type.in_(SEVERITY_ROUTES[level]),
    )
    if org_id:
        query = query.where(AlertChannel.org_id == org_id)
    channels = list((await db.execute(query)).scalars().all())
    subject = f"[{level.upper()}] DataTrust Sentinel: {asset_name or 'alert'}"
    deliveries: list[dict] = []

    for channel in channels:
        wanted = (channel.configuration or {}).get("severity_filter")
        if wanted and level not in wanted and severity not in wanted:
            continue
        error_msg: str | None = None
        attempts = 0
        if await _is_duplicate(anomaly_id or incident_id, str(channel.id)):
            status = "suppressed"
        elif level == "info" and channel.channel_type == "email":
            await _buffer_for_digest(str(channel.id), message)
            status = "digested"
        else:
            attempts = 1
            try:
                status = "sent" if await _send(channel, message, level, subject, anomaly_id) else "failed"
            except Exception as exc:
                status, error_msg = "failed", type(exc).__name__
                logger.exception("Alert dispatch failed for channel %s", channel.name)

        db.add(
            AlertDelivery(
                channel_id=channel.id,
                anomaly_id=uuid.UUID(anomaly_id) if anomaly_id else None,
                incident_id=uuid.UUID(incident_id) if incident_id else None,
                status=status,
                attempts=attempts,
                last_error=error_msg,
                sent_at=datetime.now(UTC) if status == "sent" else None,
            )
        )
        if status == "sent":
            emit(db, EventType.ALERT_SENT, "alert_channel", channel.id, f"Alert sent to {channel.name}")
        deliveries.append({"channel": channel.name, "type": channel.channel_type, "status": status})

    await db.flush()
    return deliveries


async def flush_digests(db: AsyncSession) -> int:
    """Send one email per channel with everything buffered since the last run."""
    channels = (
        (
            await db.execute(
                select(AlertChannel).where(AlertChannel.channel_type == "email", AlertChannel.enabled.is_(True))
            )
        )
        .scalars()
        .all()
    )
    sent = 0
    for channel in channels:
        messages = await _take_digest(str(channel.id))
        if not messages:
            continue
        ok = await _send(
            channel, "\n".join(messages), "info", f"DataTrust Sentinel digest: {len(messages)} alerts", None
        )
        db.add(
            AlertDelivery(
                channel_id=channel.id,
                status="sent" if ok else "failed",
                attempts=1,
                sent_at=datetime.now(UTC) if ok else None,
            )
        )
        sent += ok
    await db.flush()
    return sent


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
        sent_at=datetime.now(UTC) if success else None,
    )
    db.add(delivery)
    await db.flush()
    return {"success": success, "error": error_msg}
