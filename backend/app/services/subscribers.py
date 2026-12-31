"""Connect platform events to alerting and outbound webhooks."""

from __future__ import annotations

import uuid

from app.database import async_session_factory
from app.services.alert_dispatcher import dispatch_alert
from app.services.event_bus import Event, EventType, subscribe
from app.services.webhook import dispatch_webhooks

ALERTING = [EventType.ANOMALY_DETECTED, EventType.INCIDENT_CREATED, EventType.SCHEMA_CHANGED]


async def _alert(event: Event) -> None:
    payload = event.payload
    severity = payload.get("severity", "warning")
    if severity == "info":
        return
    async with async_session_factory() as db:
        await dispatch_alert(
            db,
            severity,
            payload["summary"],
            anomaly_id=payload["resource_id"] if payload["resource_type"] == "anomaly" else None,
            incident_id=payload["resource_id"] if payload["resource_type"] == "incident" else None,
            asset_name=payload.get("asset_name"),
            org_id=uuid.UUID(payload["org_id"]) if payload.get("org_id") else None,
        )
        await db.commit()


async def _webhooks(event: Event) -> None:
    async with async_session_factory() as db:
        await dispatch_webhooks(event, db)
        await db.commit()


def register_subscribers() -> None:
    subscribe(ALERTING, _alert)
    subscribe(list(EventType), _webhooks)
