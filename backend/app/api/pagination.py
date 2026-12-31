"""Keyset pagination for newest-first listings."""

import uuid

from sqlalchemy import Select, tuple_
from sqlalchemy.ext.asyncio import AsyncSession


async def apply_cursor(db: AsyncSession, query: Select, model, sort_column, pagination: dict) -> Select:
    """Order by (sort_column, id) descending and resume after the cursor row.

    The id tie-breaker matters: rows written in one transaction share a timestamp.
    """
    query = query.order_by(sort_column.desc(), model.id.desc())

    if pagination["cursor"]:
        try:
            cursor_obj = await db.get(model, uuid.UUID(pagination["cursor"]))
        except ValueError:
            cursor_obj = None
        if cursor_obj:
            query = query.where(
                tuple_(sort_column, model.id) < tuple_(getattr(cursor_obj, sort_column.key), cursor_obj.id)
            )

    return query.limit(pagination["limit"] + 1)
