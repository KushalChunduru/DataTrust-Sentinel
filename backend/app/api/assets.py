import uuid
from datetime import UTC, datetime
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import cursor_params, get_session
from app.api.pagination import apply_cursor
from app.auth import require_permission
from app.ml.drift import detect_drift_from_profiles, drift_report_to_dict
from app.models.asset import Asset, Column, SchemaSnapshot
from app.models.schema_change import SchemaChangeEvent
from app.models.user import User
from app.schemas.asset import AssetResponse, AssetUpdate, ColumnResponse, SchemaChangeSummary
from app.schemas.common import CursorPage
from app.services.cache import get_or_set
from app.services.data_access import recent_snapshots

router = APIRouter()


@router.get("", response_model=CursorPage[AssetResponse])
async def list_assets(
    user=require_permission("assets", "r"),
    source_id: uuid.UUID | None = Query(None),
    domain: str | None = Query(None),
    pagination: dict = Depends(cursor_params),
    db: AsyncSession = Depends(get_session),
    sort: Literal["created_at", "name", "criticality"] = Query("created_at"),
    order: Literal["asc", "desc"] = Query("desc"),
):
    """List assets, cursor paginated."""

    async def build() -> CursorPage[AssetResponse]:
        query = select(Asset)
        if source_id:
            query = query.where(Asset.source_id == source_id)
        if domain:
            query = query.where(Asset.domain == domain)
        query = await apply_cursor(db, query, Asset, getattr(Asset, sort), pagination, order == "asc")
        items = list((await db.execute(query)).scalars().all())
        has_more = len(items) > pagination["limit"]
        items = items[: pagination["limit"]]
        return CursorPage(
            items=[AssetResponse.model_validate(a) for a in items],
            next_cursor=str(items[-1].id) if has_more and items else None,
            has_more=has_more,
        )

    key = f"{source_id}:{domain}:{sort}:{order}:{pagination['cursor']}:{pagination['limit']}"
    return await get_or_set("asset_lists", key, build)


# Declared before "/{asset_id}" so the fixed path is not read as an asset id.
@router.get("/schema-changes", response_model=CursorPage[SchemaChangeSummary])
async def list_all_schema_changes(
    pagination: dict = Depends(cursor_params),
    db: AsyncSession = Depends(get_session),
    _auth=require_permission("assets", "r"),
) -> Any:
    """Schema changes across all assets, newest first, cursor paginated."""
    query = await apply_cursor(
        db, select(SchemaChangeEvent), SchemaChangeEvent, SchemaChangeEvent.detected_at, pagination
    )
    events = list((await db.execute(query)).scalars().all())
    has_more = len(events) > pagination["limit"]
    events = events[: pagination["limit"]]
    rows = await db.execute(select(Asset.id, Asset.name).where(Asset.id.in_({e.asset_id for e in events})))
    names = {asset_id: name for asset_id, name in rows.all()}
    fields = [f for f in SchemaChangeSummary.model_fields if f != "asset_name"]
    items = [
        SchemaChangeSummary(asset_name=names.get(e.asset_id, ""), **{f: getattr(e, f) for f in fields}) for e in events
    ]
    return CursorPage(items=items, next_cursor=str(events[-1].id) if has_more else None, has_more=has_more)


async def _profile_response(db: AsyncSession, asset_id: uuid.UUID, newest: bool) -> dict:
    if await db.get(Asset, asset_id) is None:
        raise HTTPException(status_code=404, detail="Asset not found")
    order = SchemaSnapshot.captured_at.desc() if newest else SchemaSnapshot.captured_at.asc()
    snapshots = (
        await db.execute(select(SchemaSnapshot).where(SchemaSnapshot.asset_id == asset_id).order_by(order))
    ).scalars()
    for snapshot in snapshots:
        if isinstance(snapshot.columns_json.get("columns"), list):
            return {
                "asset_id": str(asset_id),
                "run_id": str(snapshot.id),
                "captured_at": snapshot.captured_at.isoformat(),
                "profile": snapshot.columns_json,
            }
    raise HTTPException(status_code=404, detail="The asset has not been profiled")


@router.get("/{asset_id}/profile/latest")
async def get_latest_profile(
    asset_id: uuid.UUID, _auth=require_permission("assets", "r"), db: AsyncSession = Depends(get_session)
):
    """Most recent profiling snapshot of the asset."""
    return await get_or_set("profiling", f"{asset_id}:latest", lambda: _profile_response(db, asset_id, newest=True))


@router.get("/{asset_id}/profile/baseline")
async def get_baseline_profile(
    asset_id: uuid.UUID, _auth=require_permission("assets", "r"), db: AsyncSession = Depends(get_session)
):
    """The first profile of the asset, which later ones are compared with."""
    return await get_or_set("profiling", f"{asset_id}:baseline", lambda: _profile_response(db, asset_id, newest=False))


@router.get("/{asset_id}", response_model=AssetResponse)
async def get_asset(
    asset_id: uuid.UUID, user=require_permission("assets", "r"), db: AsyncSession = Depends(get_session)
):
    """Get one asset."""
    asset = await db.get(Asset, asset_id)
    if not asset:
        raise HTTPException(status_code=404, detail="Asset not found")
    return AssetResponse.model_validate(asset)


@router.put("/{asset_id}", response_model=AssetResponse)
async def update_asset(
    asset_id: uuid.UUID,
    body: AssetUpdate,
    _auth=require_permission("assets", "u"),
    db: AsyncSession = Depends(get_session),
):
    """Update asset metadata such as domain, owner or criticality."""
    asset = await db.get(Asset, asset_id)
    if not asset:
        raise HTTPException(status_code=404, detail="Asset not found")

    for field, value in body.model_dump(exclude_unset=True).items():
        setattr(asset, field, value)

    await db.flush()
    await db.refresh(asset)
    return AssetResponse.model_validate(asset)


@router.get("/{asset_id}/columns", response_model=list[ColumnResponse])
async def list_asset_columns(
    asset_id: uuid.UUID, user=require_permission("assets", "r"), db: AsyncSession = Depends(get_session)
):
    """Columns of the asset."""
    result = await db.execute(select(Column).where(Column.asset_id == asset_id).order_by(Column.ordinal_position))
    return [ColumnResponse.model_validate(c) for c in result.scalars().all()]


@router.get("/{asset_id}/drift")
async def get_asset_drift(
    asset_id: uuid.UUID,
    _auth=require_permission("assets", "r"),
    db: AsyncSession = Depends(get_session),
):
    """Drift between the two most recent profiling snapshots of an asset."""
    if await db.get(Asset, asset_id) is None:
        raise HTTPException(status_code=404, detail="Asset not found")

    snapshots = [s for s in await recent_snapshots(db, asset_id, 10) if isinstance(s.columns_json.get("columns"), list)]
    if len(snapshots) < 2:
        return {
            "asset_id": str(asset_id),
            "has_drift": False,
            "summary": {"none": 0, "moderate": 0, "significant": 0},
            "columns": [],
            "note": "Two profiling runs are needed before drift can be measured",
        }

    current, reference = snapshots[0], snapshots[1]
    report = detect_drift_from_profiles(reference.columns_json, current.columns_json)
    return {
        "asset_id": str(asset_id),
        "reference_captured_at": reference.captured_at.isoformat(),
        "current_captured_at": current.captured_at.isoformat(),
        **drift_report_to_dict(report),
    }


@router.get("/{asset_id}/schema-changes")
async def list_schema_changes(
    asset_id: uuid.UUID,
    pagination: dict = Depends(cursor_params),
    db: AsyncSession = Depends(get_session),
    _auth=require_permission("assets", "r"),
):
    """Paginated history of schema change events for an asset."""
    query = (
        select(SchemaChangeEvent)
        .where(SchemaChangeEvent.asset_id == asset_id)
        .order_by(SchemaChangeEvent.detected_at.desc())
    )

    if pagination["cursor"]:
        try:
            cursor_id = uuid.UUID(pagination["cursor"])
            cursor_event = await db.get(SchemaChangeEvent, cursor_id)
            if cursor_event:
                query = query.where(SchemaChangeEvent.detected_at < cursor_event.detected_at)
        except ValueError:
            pass

    query = query.limit(pagination["limit"] + 1)
    result = await db.execute(query)
    items = list(result.scalars().all())

    has_more = len(items) > pagination["limit"]
    if has_more:
        items = items[: pagination["limit"]]

    return {
        "items": [
            {
                "id": str(e.id),
                "asset_id": str(e.asset_id),
                "detected_at": e.detected_at.isoformat() if e.detected_at else None,
                "change_type": e.change_type,
                "column_name": e.column_name,
                "previous_value": e.previous_value,
                "current_value": e.current_value,
                "severity": e.severity,
                "schema_hash": e.schema_hash,
                "acknowledged_by": str(e.acknowledged_by) if e.acknowledged_by else None,
                "acknowledged_at": e.acknowledged_at.isoformat() if e.acknowledged_at else None,
            }
            for e in items
        ],
        "next_cursor": str(items[-1].id) if has_more and items else None,
        "has_more": has_more,
    }


@router.post("/{asset_id}/schema-changes/{event_id}/acknowledge")
async def acknowledge_schema_change(
    asset_id: uuid.UUID,
    event_id: uuid.UUID,
    acknowledged_by: uuid.UUID | None = Query(None, description="User acknowledging the change"),
    db: AsyncSession = Depends(get_session),
    _auth=require_permission("assets", "u"),
):
    """Acknowledge a schema change event."""
    event = await db.get(SchemaChangeEvent, event_id)
    if not event or event.asset_id != asset_id:
        raise HTTPException(status_code=404, detail="Schema change event not found")

    if event.acknowledged_at:
        raise HTTPException(status_code=409, detail="Already acknowledged")

    if acknowledged_by and await db.get(User, acknowledged_by) is None:
        raise HTTPException(status_code=422, detail="Unknown user")

    event.acknowledged_at = datetime.now(UTC)
    event.acknowledged_by = acknowledged_by
    await db.flush()

    return {
        "id": str(event.id),
        "acknowledged_at": event.acknowledged_at.isoformat(),
        "status": "acknowledged",
    }
