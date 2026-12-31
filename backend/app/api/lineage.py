import uuid
from collections import deque
from collections.abc import Sequence
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import cursor_params, get_session
from app.api.pagination import apply_cursor
from app.auth import require_permission
from app.models.asset import Asset
from app.models.lineage import LineageEdge, LineageEvent
from app.models.user import User
from app.schemas.common import CursorPage
from app.schemas.lineage import (
    ImpactNode,
    LineageEdgeResponse,
    LineageGraph,
    LineageIngestResponse,
    LineageNode,
    OpenLineageDataset,
    OpenLineageEvent,
)
from app.services.cache import get_or_set

router = APIRouter()


@router.get("/graph", response_model=LineageGraph)
async def get_lineage_graph(
    db: AsyncSession = Depends(get_session),
    _auth: User = require_permission("lineage", "r"),
) -> Any:
    """The full lineage graph."""

    async def build() -> LineageGraph:
        edges = list((await db.execute(select(LineageEdge).order_by(LineageEdge.created_at))).scalars().all())
        asset_ids = {e.source_asset_id for e in edges} | {e.target_asset_id for e in edges}
        assets: Sequence[Asset] = []
        if asset_ids:
            assets = (await db.execute(select(Asset).where(Asset.id.in_(asset_ids)))).scalars().all()
        return LineageGraph(
            nodes=[
                LineageNode(
                    id=a.id,
                    name=a.name,
                    fully_qualified_name=a.fully_qualified_name,
                    asset_type=a.asset_type,
                    quality_score=a.quality_score,
                    domain=a.domain,
                    trust_score=None if a.quality_score is None else round(a.quality_score * 100, 2),
                )
                for a in assets
            ],
            edges=[LineageEdgeResponse.model_validate(e) for e in edges],
        )

    return await get_or_set("lineage", "graph", build)


async def _bfs_traversal(
    db: AsyncSession,
    start_asset_id: uuid.UUID,
    direction: str,
) -> list[ImpactNode]:
    start = await db.get(Asset, start_asset_id)
    if not start:
        raise HTTPException(status_code=404, detail="Asset not found")

    visited: set[uuid.UUID] = {start_asset_id}
    queue: deque[tuple[uuid.UUID, int]] = deque([(start_asset_id, 0)])
    result_nodes: list[ImpactNode] = []

    while queue:
        current_id, depth = queue.popleft()

        if direction == "downstream":
            edge_query = select(LineageEdge).where(LineageEdge.source_asset_id == current_id)
        else:
            edge_query = select(LineageEdge).where(LineageEdge.target_asset_id == current_id)

        edges_result = await db.execute(edge_query)
        for edge in edges_result.scalars().all():
            next_id = edge.target_asset_id if direction == "downstream" else edge.source_asset_id
            if next_id not in visited:
                visited.add(next_id)
                asset = await db.get(Asset, next_id)
                if asset:
                    result_nodes.append(
                        ImpactNode(
                            asset_id=asset.id,
                            name=asset.name,
                            asset_type=asset.asset_type,
                            hop_distance=depth + 1,
                        )
                    )
                    queue.append((next_id, depth + 1))

    return result_nodes


@router.get("/impact/{asset_id}", response_model=list[ImpactNode])
async def get_downstream_impact(
    asset_id: uuid.UUID,
    db: AsyncSession = Depends(get_session),
    _auth: User = require_permission("lineage", "r"),
) -> Any:
    """Everything downstream of an asset, with hop distance."""
    return await _bfs_traversal(db, asset_id, "downstream")


@router.get("/upstream/{asset_id}", response_model=list[ImpactNode])
async def get_upstream_lineage(
    asset_id: uuid.UUID,
    db: AsyncSession = Depends(get_session),
    _auth: User = require_permission("lineage", "r"),
) -> Any:
    """Everything upstream of an asset, with hop distance."""
    return await _bfs_traversal(db, asset_id, "upstream")


async def _resolve(db: AsyncSession, dataset: OpenLineageDataset) -> Asset | None:
    for reference in (f"{dataset.namespace}.{dataset.name}", dataset.name):
        found = await db.execute(
            select(Asset).where(Asset.fully_qualified_name == reference).order_by(Asset.created_at).limit(1)
        )
        asset = found.scalar_one_or_none()
        if asset:
            return asset
    return None


@router.post("/events", response_model=LineageIngestResponse, status_code=201)
async def ingest_openlineage_event(
    body: OpenLineageEvent,
    db: AsyncSession = Depends(get_session),
    _auth: User = require_permission("lineage", "c"),
) -> Any:
    """Accept an OpenLineage RunEvent, keep it as received and update the lineage edges."""
    record = LineageEvent(
        event_type=body.eventType,
        event_time=body.eventTime,
        run_id=body.run.runId,
        job_namespace=body.job.namespace,
        job_name=body.job.name,
        payload=body.model_dump(mode="json"),
    )
    db.add(record)

    sources: list[Asset] = []
    targets: list[Asset] = []
    unresolved: list[str] = []
    for datasets, found in ((body.inputs, sources), (body.outputs, targets)):
        for dataset in datasets:
            asset = await _resolve(db, dataset)
            if asset:
                found.append(asset)
            else:
                unresolved.append(f"{dataset.namespace}.{dataset.name}")

    created = updated = 0
    facet = {"event_type": body.eventType, "job": body.job.model_dump(), "run": body.run.model_dump()}
    for source in sources:
        for target in targets:
            if source.id == target.id:
                continue
            edge = (
                await db.execute(
                    select(LineageEdge)
                    .where(
                        LineageEdge.source_asset_id == source.id,
                        LineageEdge.target_asset_id == target.id,
                        LineageEdge.edge_type == "transform",
                    )
                    .limit(1)
                )
            ).scalar_one_or_none()
            # A run emits START and COMPLETE for the same datasets; the edge is stored once.
            if edge:
                edge.job_facet = facet
                updated += 1
            else:
                db.add(
                    LineageEdge(
                        source_asset_id=source.id, target_asset_id=target.id, edge_type="transform", job_facet=facet
                    )
                )
                await db.flush()
                created += 1

    await db.flush()
    return LineageIngestResponse(
        event_id=record.id, created_edges=created, updated_edges=updated, unresolved_datasets=unresolved
    )


@router.get("/edges", response_model=CursorPage[LineageEdgeResponse])
async def list_edges(
    source_asset_id: uuid.UUID | None = None,
    target_asset_id: uuid.UUID | None = None,
    pagination: dict = Depends(cursor_params),
    db: AsyncSession = Depends(get_session),
    _auth: User = require_permission("lineage", "r"),
) -> Any:
    """List lineage edges."""
    query = select(LineageEdge)

    if source_asset_id:
        query = query.where(LineageEdge.source_asset_id == source_asset_id)
    if target_asset_id:
        query = query.where(LineageEdge.target_asset_id == target_asset_id)

    query = await apply_cursor(db, query, LineageEdge, LineageEdge.created_at, pagination)
    result = await db.execute(query)
    items = list(result.scalars().all())

    has_more = len(items) > pagination["limit"]
    if has_more:
        items = items[: pagination["limit"]]

    return CursorPage(
        items=[LineageEdgeResponse.model_validate(e) for e in items],
        next_cursor=str(items[-1].id) if has_more and items else None,
        has_more=has_more,
    )


@router.delete("/edges/{edge_id}", status_code=204)
async def delete_edge(
    edge_id: uuid.UUID,
    db: AsyncSession = Depends(get_session),
    _auth: User = require_permission("lineage", "d"),
) -> None:
    """Remove a stale lineage edge."""
    edge = await db.get(LineageEdge, edge_id)
    if not edge:
        raise HTTPException(status_code=404, detail="Edge not found")
    await db.delete(edge)
