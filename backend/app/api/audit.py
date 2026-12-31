import uuid
from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, Query
from pydantic import IPvAnyAddress
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import cursor_params, get_session
from app.api.pagination import apply_cursor
from app.auth import require_permission
from app.models.audit import AuditEvent
from app.models.user import User
from app.schemas.audit import AuditEventResponse
from app.schemas.common import CursorPage

router = APIRouter()


@router.get("", response_model=CursorPage[AuditEventResponse])
async def list_audit_events(
    user_id: uuid.UUID | None = None,
    action: str | None = None,
    resource_type: str | None = None,
    ip_address: IPvAnyAddress | None = None,
    start_date: datetime | None = Query(None, description="Filter events after this timestamp"),
    end_date: datetime | None = Query(None, description="Filter events before this timestamp"),
    pagination: dict = Depends(cursor_params),
    db: AsyncSession = Depends(get_session),
    _auth: User = require_permission("audit", "r"),
) -> Any:
    """Audit trail, filterable by user, action, resource, date and IP address. Entries cannot be changed."""
    org_id = _auth.org_id
    query = select(AuditEvent).where(AuditEvent.org_id == org_id)

    if user_id:
        query = query.where(AuditEvent.actor_id == user_id)
    if action:
        query = query.where(AuditEvent.action == action)
    if resource_type:
        query = query.where(AuditEvent.resource_type == resource_type)
    if ip_address:
        query = query.where(AuditEvent.ip_address == str(ip_address))
    if start_date:
        query = query.where(AuditEvent.timestamp >= start_date)
    if end_date:
        query = query.where(AuditEvent.timestamp <= end_date)

    query = await apply_cursor(db, query, AuditEvent, AuditEvent.timestamp, pagination)
    result = await db.execute(query)
    items = list(result.scalars().all())

    has_more = len(items) > pagination["limit"]
    if has_more:
        items = items[: pagination["limit"]]

    return CursorPage(
        items=[AuditEventResponse.model_validate(e) for e in items],
        next_cursor=str(items[-1].id) if has_more and items else None,
        has_more=has_more,
    )
