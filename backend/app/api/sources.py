import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import cursor_params, get_session
from app.auth import require_permission
from app.models.asset import Asset
from app.models.source import Source
from app.schemas.common import CursorPage
from app.schemas.source import SourceCreate, SourceResponse, SourceUpdate

router = APIRouter()


@router.get("", response_model=CursorPage[SourceResponse])
async def list_sources(
    user=require_permission("sources", "r"),
    pagination: dict = Depends(cursor_params),
    db: AsyncSession = Depends(get_session),
):
    """List data sources. Secrets in connection settings are masked."""
    query = select(Source).where(Source.org_id == user.org_id).order_by(Source.created_at.desc())

    if pagination["cursor"]:
        try:
            cursor_id = uuid.UUID(pagination["cursor"])
            cursor_source = await db.get(Source, cursor_id)
            if cursor_source:
                query = query.where(Source.created_at < cursor_source.created_at)
        except ValueError:
            pass

    query = query.limit(pagination["limit"] + 1)
    result = await db.execute(query)
    items = list(result.scalars().all())

    has_more = len(items) > pagination["limit"]
    if has_more:
        items = items[: pagination["limit"]]

    return CursorPage(
        items=[SourceResponse.model_validate(s) for s in items],
        next_cursor=str(items[-1].id) if has_more and items else None,
        has_more=has_more,
    )


@router.post("", response_model=SourceResponse, status_code=201)
async def create_source(
    body: SourceCreate,
    _auth=require_permission("sources", "c"),
    db: AsyncSession = Depends(get_session),
):
    """Register a data source."""
    source = Source(
        org_id=_auth.org_id,
        name=body.name,
        description=body.description,
        source_type=body.source_type,
        connection_params=body.connection_params,
    )
    db.add(source)
    await db.flush()
    await db.refresh(source)
    return SourceResponse.model_validate(source)


@router.get("/{source_id}", response_model=SourceResponse)
async def get_source(
    source_id: uuid.UUID,
    user=require_permission("sources", "r"),
    db: AsyncSession = Depends(get_session),
):
    """Get one data source."""
    source = await db.get(Source, source_id)
    if not source:
        raise HTTPException(status_code=404, detail="Source not found")
    return SourceResponse.model_validate(source)


@router.put("/{source_id}", response_model=SourceResponse)
async def update_source(
    source_id: uuid.UUID,
    body: SourceUpdate,
    _auth=require_permission("sources", "u"),
    db: AsyncSession = Depends(get_session),
):
    """Update a data source. Masked secrets sent back unchanged are kept."""
    source = await db.get(Source, source_id)
    if not source:
        raise HTTPException(status_code=404, detail="Source not found")

    update_data = body.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(source, field, value)

    await db.flush()
    await db.refresh(source)
    return SourceResponse.model_validate(source)


@router.delete("/{source_id}", status_code=204)
async def delete_source(
    source_id: uuid.UUID,
    _auth=require_permission("sources", "d"),
    db: AsyncSession = Depends(get_session),
):
    """Delete a source. Returns 409 while it still has assets."""
    source = await db.get(Source, source_id)
    if not source:
        raise HTTPException(status_code=404, detail="Source not found")
    in_use = await db.execute(select(Asset.id).where(Asset.source_id == source.id).limit(1))
    if in_use.first():
        raise HTTPException(status_code=409, detail="The source still has assets; delete or move them first")
    await db.delete(source)
