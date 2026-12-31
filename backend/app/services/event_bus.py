"""Central async event bus — in-process queue + Redis Pub/Sub."""

from __future__ import annotations

import asyncio
import enum
import logging
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Callable, Coroutine

from app.services.redis_client import get_redis

logger = logging.getLogger(__name__)

REDIS_CHANNEL = "dts:events"


class EventType(str, enum.Enum):
    PROFILING_COMPLETE = "PROFILING_COMPLETE"
    VALIDATION_COMPLETE = "VALIDATION_COMPLETE"
    ANOMALY_DETECTED = "ANOMALY_DETECTED"
    DRIFT_DETECTED = "DRIFT_DETECTED"
    SCHEMA_CHANGED = "SCHEMA_CHANGED"
    TRUST_SCORE_UPDATED = "TRUST_SCORE_UPDATED"
    INCIDENT_CREATED = "INCIDENT_CREATED"
    INCIDENT_RESOLVED = "INCIDENT_RESOLVED"
    RULE_FAILED = "RULE_FAILED"
    CLASSIFICATION_COMPLETE = "CLASSIFICATION_COMPLETE"
    ALERT_SENT = "ALERT_SENT"
    JOB_STARTED = "JOB_STARTED"
    JOB_FAILED = "JOB_FAILED"


@dataclass
class Event:
    event_type: EventType
    payload: dict[str, Any]
    timestamp: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    correlation_id: str = field(default_factory=lambda: str(uuid.uuid4()))

    def to_dict(self) -> dict[str, Any]:
        return {
            "event_type": self.event_type.value,
            "timestamp": self.timestamp,
            "payload": self.payload,
            "correlation_id": self.correlation_id,
        }


Callback = Callable[[Event], Coroutine[Any, Any, None]]

_subscribers: dict[EventType, list[Callback]] = {}
_queue: asyncio.Queue[Event] = asyncio.Queue()
_dispatcher_task: asyncio.Task | None = None


def subscribe(event_types: list[EventType], callback: Callback) -> None:
    for et in event_types:
        _subscribers.setdefault(et, []).append(callback)


async def publish(event: Event) -> None:
    await _queue.put(event)
    try:
        import json
        r = get_redis()
        await r.publish(REDIS_CHANNEL, json.dumps(event.to_dict()))
    except Exception:
        logger.debug("Redis pub/sub unavailable — event stays in-process only")


async def _dispatch_loop() -> None:
    while True:
        event = await _queue.get()
        callbacks = _subscribers.get(event.event_type, [])
        for cb in callbacks:
            try:
                await cb(event)
            except Exception:
                logger.exception("Event callback error for %s", event.event_type)
        _queue.task_done()


async def start_dispatcher() -> None:
    global _dispatcher_task
    if _dispatcher_task is None or _dispatcher_task.done():
        _dispatcher_task = asyncio.create_task(_dispatch_loop())
        logger.info("Event bus dispatcher started")


async def stop_dispatcher() -> None:
    global _dispatcher_task
    if _dispatcher_task and not _dispatcher_task.done():
        _dispatcher_task.cancel()
        try:
            await _dispatcher_task
        except asyncio.CancelledError:
            pass
        _dispatcher_task = None
        logger.info("Event bus dispatcher stopped")
