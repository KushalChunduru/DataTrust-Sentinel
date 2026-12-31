import uuid

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import cursor_params, get_session
from app.models.asset import Asset, Column
from app.schemas.asset import AssetCreate, AssetResponse, AssetUpdate, ColumnResponse
from app.schemas.common import CursorPage

router = APIRouter()


@router.get("", response_model=CursorPage[AssetResponse])
async def list_assets(
    source_id: uuid.UUID | None = Query(None),
    domain: str | None = Query(None),
    pagination: dict = Depends(cursor_params),
    db: AsyncSession = Depends(get_session),
):
    query = select(Asset).order_by(Asset.created_at.desc())
    if source_id:
        query = query.where(Asset.source_id == source_id)
    if domain:
        query = query.where(Asset.domain == domain)

    if pagination["cursor"]:
        try:
            cursor_id = uuid.UUID(pagination["cursor"])
            cursor_asset = await db.get(Asset, cursor_id)
            if cursor_asset:
                query = query.where(Asset.created_at < cursor_asset.created_at)
        except ValueError:
            pass

    query = query.limit(pagination["limit"] + 1)
    result = await db.execute(query)
    items = list(result.scalars().all())

    has_more = len(items) > pagination["limit"]
    if has_more:
        items = items[: pagination["limit"]]

    return CursorPage(
        items=[AssetResponse.model_validate(a) for a in items],
        next_cursor=str(items[-1].id) if has_more and items else None,
        has_more=has_more,
    )


@router.get("/{asset_id}", response_model=AssetResponse)
async def get_asset(asset_id: uuid.UUID, db: AsyncSession = Depends(get_session)):
    asset = await db.get(Asset, asset_id)
    if not asset:
        raise HTTPException(status_code=404, detail="Asset not found")
    return AssetResponse.model_validate(asset)


@router.put("/{asset_id}", response_model=AssetResponse)
async def update_asset(
    asset_id: uuid.UUID,
    body: AssetUpdate,
    db: AsyncSession = Depends(get_session),
):
    asset = await db.get(Asset, asset_id)
    if not asset:
        raise HTTPException(status_code=404, detail="Asset not found")

    for field, value in body.model_dump(exclude_unset=True).items():
        setattr(asset, field, value)

    await db.flush()
    await db.refresh(asset)
    return AssetResponse.model_validate(asset)


@router.get("/{asset_id}/columns", response_model=list[ColumnResponse])
async def list_asset_columns(asset_id: uuid.UUID, db: AsyncSession = Depends(get_session)):
    result = await db.execute(
        select(Column).where(Column.asset_id == asset_id).order_by(Column.ordinal_position)
    )
    return [ColumnResponse.model_validate(c) for c in result.scalars().all()]
