"""Central event system: in-process queue, Redis Pub/Sub between workers and a replay log."""

from __future__ import annotations

import asyncio
import enum
import json
import logging
import time
import uuid
from collections import deque
from collections.abc import Callable, Coroutine
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from app.logging_config import correlation_id_var
from app.services.redis_client import get_redis

logger = logging.getLogger(__name__)

REDIS_CHANNEL = "dts:events"
REDIS_STREAM = "dts:events:stream"
RETENTION_SECONDS = 3600
INSTANCE_ID = str(uuid.uuid4())


class EventType(enum.StrEnum):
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
    JOB_PROGRESS = "JOB_PROGRESS"
    JOB_FAILED = "JOB_FAILED"


@dataclass
class Event:
    event_type: EventType
    payload: dict[str, Any]
    timestamp: str = field(default_factory=lambda: datetime.now(UTC).isoformat())
    correlation_id: str = field(default_factory=lambda: correlation_id_var.get() or str(uuid.uuid4()))
    event_id: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "event_id": self.event_id,
            "event_type": self.event_type.value,
            "timestamp": self.timestamp,
            "payload": self.payload,
            "correlation_id": self.correlation_id,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Event:
        return cls(
            EventType(data["event_type"]),
            data["payload"],
            data["timestamp"],
            data["correlation_id"],
            data.get("event_id"),
        )


def emit(db: Any, event_type: EventType, resource_type: str, resource_id: Any, summary: str, **extra: Any) -> None:
    """Queue an event on the session; it is published once the transaction commits."""
    payload = {"resource_type": resource_type, "resource_id": str(resource_id), "summary": summary, **extra}
    db.info.setdefault("events", []).append(Event(event_type, payload))


Callback = Callable[[Event], Coroutine[Any, Any, None]]

_subscribers: dict[EventType, list[Callback]] = {}
_remote_subscribers: list[Callback] = []
_queue: asyncio.Queue[Event] | None = None
_tasks: set[asyncio.Task] = set()
_background: list[asyncio.Task] = []
_recent: deque[tuple[float, Event]] = deque(maxlen=1000)
_sequence = 0


def subscribe(event_types: list[EventType], callback: Callback) -> None:
    for et in event_types:
        callbacks = _subscribers.setdefault(et, [])
        if callback not in callbacks:
            callbacks.append(callback)


def subscribe_remote(callback: Callback) -> None:
    """Events published by other workers. Only for fan-out to this worker's own clients."""
    if callback not in _remote_subscribers:
        _remote_subscribers.append(callback)


def _redis() -> Any:
    try:
        return get_redis()
    except RuntimeError:
        return None


async def publish(event: Event) -> None:
    global _sequence
    redis = _redis()
    if redis is not None:
        try:
            minimum = int((time.time() - RETENTION_SECONDS) * 1000)
            event.event_id = await redis.xadd(
                REDIS_STREAM, {"event": json.dumps(event.to_dict(), default=str)}, minid=minimum, approximate=False
            )
            await redis.publish(REDIS_CHANNEL, json.dumps({"origin": INSTANCE_ID, **event.to_dict()}, default=str))
        except Exception:
            logger.warning("Redis unavailable; event stays in this process")
    if event.event_id is None:
        _sequence += 1
        event.event_id = f"{int(time.time() * 1000)}-{_sequence}"
    _recent.append((time.time(), event))
    if _queue is not None:
        _queue.put_nowait(event)


def _id_key(event_id: str) -> tuple[int, int]:
    millis, _, sequence = event_id.partition("-")
    return int(millis), int(sequence or 0)


async def replay_since(last_event_id: str) -> list[Event]:
    """Events newer than ``last_event_id`` that are still retained."""
    try:
        after = _id_key(last_event_id)
    except ValueError:
        return []
    redis = _redis()
    if redis is not None:
        try:
            rows = await redis.xrange(REDIS_STREAM, min=f"{after[0]}-{after[1]}", count=1000)
            events = []
            for stream_id, fields in rows:
                if _id_key(stream_id) > after:
                    event = Event.from_dict(json.loads(fields["event"]))
                    event.event_id = stream_id
                    events.append(event)
            return events
        except Exception:
            logger.warning("Redis unavailable; replaying from process memory")
    cutoff = time.time() - RETENTION_SECONDS
    return [e for at, e in _recent if at >= cutoff and e.event_id and _id_key(e.event_id) > after]


async def _run(callback: Callback, event: Event) -> None:
    try:
        await callback(event)
    except Exception:
        logger.exception("Event callback error for %s", event.event_type)


def _spawn(callback: Callback, event: Event) -> None:
    # Separate tasks: a webhook retrying for seconds must not delay everyone else.
    task = asyncio.create_task(_run(callback, event))
    _tasks.add(task)
    task.add_done_callback(_tasks.discard)


async def _dispatch_loop(queue: asyncio.Queue[Event]) -> None:
    while True:
        event = await queue.get()
        for callback in _subscribers.get(event.event_type, []):
            _spawn(callback, event)
        queue.task_done()


async def _listen_remote() -> None:
    redis = _redis()
    if redis is None:
        return
    try:
        pubsub = redis.pubsub()
        await pubsub.subscribe(REDIS_CHANNEL)
        async for message in pubsub.listen():
            if message.get("type") != "message":
                continue
            data = json.loads(message["data"])
            if data.pop("origin", None) == INSTANCE_ID:
                continue
            event = Event.from_dict(data)
            for callback in _remote_subscribers:
                _spawn(callback, event)
    except asyncio.CancelledError:
        raise
    except Exception:
        logger.warning("Lost the Redis subscription; events from other workers are not forwarded")


async def start_dispatcher() -> None:
    global _queue
    if _background:
        return
    _queue = asyncio.Queue()
    _background.extend([asyncio.create_task(_dispatch_loop(_queue)), asyncio.create_task(_listen_remote())])
    logger.info("Event bus dispatcher started")


async def drain() -> None:
    """Wait until everything published so far has been handled."""
    if _queue is not None:
        await _queue.join()
    while _tasks:
        await asyncio.gather(*list(_tasks), return_exceptions=True)


async def stop_dispatcher(timeout: float = 10.0) -> None:
    global _queue
    if not _background:
        return
    try:
        await asyncio.wait_for(drain(), timeout)
    except TimeoutError:
        logger.warning("Some event handlers did not finish before shutdown")
    for task in _background:
        task.cancel()
    await asyncio.gather(*_background, return_exceptions=True)
    _background.clear()
    _queue = None
    logger.info("Event bus dispatcher stopped")
