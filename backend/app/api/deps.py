"""Shared API dependencies."""

import uuid

from fastapi import Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db

ORG_HEADER = "X-Organization-Id"


async def get_session(db: AsyncSession = Depends(get_db)) -> AsyncSession:
    return db


def cursor_params(
    cursor: str | None = Query(None, description="Pagination cursor"),
    limit: int = Query(50, ge=1, le=200, description="Items per page"),
) -> dict:
    return {"cursor": cursor, "limit": limit}


def get_default_org_id() -> uuid.UUID:
    """Placeholder org ID for single-tenant development."""
    return uuid.UUID("00000000-0000-0000-0000-000000000001")
