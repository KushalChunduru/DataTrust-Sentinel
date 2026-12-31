"""WebSocket endpoint for real-time event streaming."""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import uuid
from typing import Any

from fastapi import APIRouter, Query, WebSocket, WebSocketDisconnect

from app.auth import decode_token, is_blacklisted
from app.database import async_session_factory
from app.models.user import User
from app.services.event_bus import Event, EventType, replay_since, subscribe, subscribe_remote

logger = logging.getLogger(__name__)
router = APIRouter()

_connections: set[_WsClient] = set()

HEARTBEAT_INTERVAL = 30
MISSED_PONG_LIMIT = 3


class _WsClient:
    __slots__ = ("ws", "subscriptions", "_missed_pongs")

    def __init__(self, ws: WebSocket) -> None:
        self.ws = ws
        self.subscriptions: set[EventType] = set()
        self._missed_pongs = 0

    async def send_event(self, event: Event) -> None:
        if event.event_type in self.subscriptions:
            await self.ws.send_json(event.to_dict())


async def _broadcast(event: Event) -> None:
    dead: list[_WsClient] = []
    for client in _connections:
        try:
            await client.send_event(event)
        except Exception:
            dead.append(client)
    for c in dead:
        _connections.discard(c)


def _register_broadcast() -> None:
    subscribe(list(EventType), _broadcast)
    subscribe_remote(_broadcast)


_register_broadcast()


async def _validate_token(token: str, redis: Any) -> dict | None:
    """Accept only an unrevoked access token that belongs to an active user."""
    claims = decode_token(token, "access")
    if claims is None or await is_blacklisted(redis, claims["jti"]):
        return None
    async with async_session_factory() as db:
        user = await db.get(User, uuid.UUID(claims["sub"]))
    return claims if user and user.is_active else None


@router.websocket("/ws/events")
async def ws_events(websocket: WebSocket, token: str = Query(...)):
    claims = await _validate_token(token, getattr(websocket.app.state, "redis", None))
    if claims is None:
        await websocket.close(code=4001, reason="Invalid token")
        return

    await websocket.accept()
    client = _WsClient(websocket)
    _connections.add(client)
    logger.info("WS client connected (user=%s)", claims.get("sub"))

    async def _heartbeat() -> None:
        while True:
            await asyncio.sleep(HEARTBEAT_INTERVAL)
            try:
                await websocket.send_json({"type": "ping"})
                client._missed_pongs += 1
                if client._missed_pongs >= MISSED_PONG_LIMIT:
                    await websocket.close(code=4002, reason="Heartbeat timeout")
                    return
            except Exception:
                return

    hb_task = asyncio.create_task(_heartbeat())
    try:
        while True:
            raw = await websocket.receive_text()
            try:
                msg = json.loads(raw)
            except json.JSONDecodeError:
                continue

            if not isinstance(msg, dict):
                continue

            if "pong" in msg or msg.get("type") == "pong":
                client._missed_pongs = 0

            if "subscribe" in msg:
                for name in msg["subscribe"]:
                    with contextlib.suppress(ValueError):
                        client.subscriptions.add(EventType(name))

            if msg.get("last_event_id"):
                for missed in await replay_since(str(msg["last_event_id"])):
                    await client.send_event(missed)

            if "unsubscribe" in msg:
                for name in msg["unsubscribe"]:
                    with contextlib.suppress(ValueError):
                        client.subscriptions.discard(EventType(name))
    except WebSocketDisconnect:
        pass
    finally:
        hb_task.cancel()
        _connections.discard(client)
        logger.info("WS client disconnected (user=%s)", claims.get("sub"))
