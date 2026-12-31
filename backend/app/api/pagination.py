"""Keyset pagination for newest-first listings."""

import uuid

from sqlalchemy import Select, tuple_
from sqlalchemy.ext.asyncio import AsyncSession


async def apply_cursor(
    db: AsyncSession, query: Select, model, sort_column, pagination: dict, ascending: bool = False
) -> Select:
    """Order by (sort_column, id), newest first unless ``ascending`` and resume after the cursor row.

    The id tie-breaker matters: rows written in one transaction share a timestamp.
    """
    if ascending:
        query = query.order_by(sort_column.asc(), model.id.asc())
    else:
        query = query.order_by(sort_column.desc(), model.id.desc())

    if pagination["cursor"]:
        try:
            cursor_obj = await db.get(model, uuid.UUID(pagination["cursor"]))
        except ValueError:
            cursor_obj = None
        if cursor_obj:
            key = tuple_(sort_column, model.id)
            last = tuple_(getattr(cursor_obj, sort_column.key), cursor_obj.id)
            query = query.where(key > last if ascending else key < last)

    return query.limit(pagination["limit"] + 1)
