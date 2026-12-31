"""Audit logging middleware — auto-logs all mutating API calls."""

import hashlib
import ipaddress
import logging
import re
import time
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import Response

from app.database import async_session_factory
from app.models.audit import AuditEvent

logger = logging.getLogger(__name__)

MUTATING_METHODS = {"POST", "PUT", "PATCH", "DELETE"}

RESOURCE_PATTERN = re.compile(r"/api/v1/([\w-]+)")
UUID_PATTERN = re.compile(r"[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}")
CHAIN_LOCK = 0x4454534155  # serialises writers so the hash chain cannot fork


def _client_ip(request: Request) -> str | None:
    """The column is typed INET, so anything that is not an address (e.g. a socket path) is stored as null."""
    try:
        return str(ipaddress.ip_address(request.client.host)) if request.client else None
    except ValueError:
        return None


class AuditLogMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        if request.method not in MUTATING_METHODS:
            return await call_next(request)

        start = time.monotonic()

        body_bytes = await request.body()
        body_hash = hashlib.sha256(body_bytes).hexdigest() if body_bytes else None

        response = await call_next(request)

        duration_ms = int((time.monotonic() - start) * 1000)

        actor_id = getattr(request.state, "user_id", None)
        org_id = getattr(request.state, "org_id", None)
        if not actor_id or not org_id:
            return response

        match = RESOURCE_PATTERN.search(request.url.path)
        resource_type = match.group(1) if match else "unknown"
        ids = UUID_PATTERN.findall(request.url.path)
        resource_id = uuid.UUID(ids[0]) if ids else uuid.UUID(int=0)

        request_id = getattr(request.state, "request_id", str(uuid.uuid4()))

        try:
            async with async_session_factory() as session:
                await session.execute(select(func.pg_advisory_xact_lock(CHAIN_LOCK)))
                last_event = await session.execute(
                    select(AuditEvent.row_hash, AuditEvent.timestamp).order_by(AuditEvent.timestamp.desc()).limit(1)
                )
                last = last_event.first()
                prev_hash = last.row_hash if last else "genesis"
                # Taken under the lock and strictly increasing, so sorting by time gives chain order
                # even when the clock is too coarse to separate two writes.
                timestamp = datetime.now(UTC)
                if last:
                    timestamp = max(timestamp, last.timestamp + timedelta(microseconds=1))

                row_data = (
                    f"{actor_id}:{request.method}:{request.url.path}:{body_hash}:{response.status_code}:{prev_hash}"
                )
                row_hash = hashlib.sha256(row_data.encode()).hexdigest()

                event = AuditEvent(
                    timestamp=timestamp,
                    org_id=uuid.UUID(org_id),
                    actor_id=uuid.UUID(actor_id),
                    action=f"{request.method} {request.url.path}"[:100],
                    resource_type=resource_type,
                    resource_id=resource_id,
                    changes={
                        "body_hash": body_hash,
                        "correlation_id": request_id,
                        "duration_ms": duration_ms,
                        "status": response.status_code,
                    },
                    ip_address=_client_ip(request),
                    user_agent=request.headers.get("user-agent"),
                    prev_hash=prev_hash,
                    row_hash=row_hash,
                )
                session.add(event)
                await session.commit()
        except Exception:
            logger.exception("Failed to write audit event")

        return response
