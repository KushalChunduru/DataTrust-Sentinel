import uuid
from collections import deque

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import cursor_params, get_session
from app.api.pagination import apply_cursor
from app.auth import require_permission
from app.models.asset import Asset
from app.models.lineage import LineageEdge
from app.schemas.common import CursorPage
from app.schemas.lineage import (
    ImpactNode,
    LineageEdgeResponse,
    LineageGraph,
    LineageNode,
    OpenLineageEvent,
)

router = APIRouter()


@router.get("/graph", response_model=LineageGraph)
async def get_lineage_graph(
    db: AsyncSession = Depends(get_session),
    _auth=require_permission("assets", "r"),
):
    edges_result = await db.execute(select(LineageEdge))
    edges = list(edges_result.scalars().all())

    asset_ids = set()
    for e in edges:
        asset_ids.add(e.source_asset_id)
        asset_ids.add(e.target_asset_id)

    nodes = []
    if asset_ids:
        assets_result = await db.execute(select(Asset).where(Asset.id.in_(asset_ids)))
        for a in assets_result.scalars().all():
            nodes.append(LineageNode(
                id=a.id,
                name=a.name,
                fully_qualified_name=a.fully_qualified_name,
                asset_type=a.asset_type,
                quality_score=a.quality_score,
                domain=a.domain,
            ))

    return LineageGraph(
        nodes=nodes,
        edges=[LineageEdgeResponse.model_validate(e) for e in edges],
    )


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
                    result_nodes.append(ImpactNode(
                        asset_id=asset.id,
                        name=asset.name,
                        asset_type=asset.asset_type,
                        hop_distance=depth + 1,
                    ))
                    queue.append((next_id, depth + 1))

    return result_nodes


@router.get("/impact/{asset_id}", response_model=list[ImpactNode])
async def get_downstream_impact(
    asset_id: uuid.UUID,
    db: AsyncSession = Depends(get_session),
    _auth=require_permission("assets", "r"),
):
    return await _bfs_traversal(db, asset_id, "downstream")


@router.get("/upstream/{asset_id}", response_model=list[ImpactNode])
async def get_upstream_lineage(
    asset_id: uuid.UUID,
    db: AsyncSession = Depends(get_session),
    _auth=require_permission("assets", "r"),
):
    return await _bfs_traversal(db, asset_id, "upstream")


@router.post("/events", status_code=201)
async def ingest_openlineage_event(
    body: OpenLineageEvent,
    db: AsyncSession = Depends(get_session),
    _auth=require_permission("sources", "c"),
):
    created_edges = []
    for input_ds in body.inputs:
        source_result = await db.execute(
            select(Asset).where(Asset.fully_qualified_name == f"{input_ds.namespace}.{input_ds.name}")
        )
        source_asset = source_result.scalars().first()

        for output_ds in body.outputs:
            target_result = await db.execute(
                select(Asset).where(Asset.fully_qualified_name == f"{output_ds.namespace}.{output_ds.name}")
            )
            target_asset = target_result.scalars().first()

            if source_asset and target_asset:
                # A run emits START and COMPLETE for the same datasets; store the edge once.
                existing = await db.execute(select(LineageEdge.id).where(
                    LineageEdge.source_asset_id == source_asset.id,
                    LineageEdge.target_asset_id == target_asset.id,
                    LineageEdge.edge_type == "transform",
                ))
                if existing.first():
                    continue
                edge = LineageEdge(
                    source_asset_id=source_asset.id,
                    target_asset_id=target_asset.id,
                    edge_type="transform",
                    job_facet={
                        "event_type": body.eventType,
                        "job": body.job.model_dump(),
                        "run": body.run.model_dump(),
                    },
                )
                db.add(edge)
                created_edges.append(edge)

    await db.flush()
    return {"created_edges": len(created_edges)}


@router.get("/edges", response_model=CursorPage[LineageEdgeResponse])
async def list_edges(
    source_asset_id: uuid.UUID | None = None,
    target_asset_id: uuid.UUID | None = None,
    pagination: dict = Depends(cursor_params),
    db: AsyncSession = Depends(get_session),
    _auth=require_permission("assets", "r"),
):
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
    _auth=require_permission("sources", "d"),
):
    edge = await db.get(LineageEdge, edge_id)
    if not edge:
        raise HTTPException(status_code=404, detail="Edge not found")
    await db.delete(edge)
