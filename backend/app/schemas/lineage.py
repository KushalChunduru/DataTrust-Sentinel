import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel

from app.schemas.common import ORMBase, RequestModel


class LineageNode(BaseModel):
    id: uuid.UUID
    name: str
    fully_qualified_name: str
    asset_type: str
    quality_score: float | None = None
    domain: str | None = None


class LineageEdgeResponse(ORMBase):
    id: uuid.UUID
    source_asset_id: uuid.UUID
    target_asset_id: uuid.UUID
    edge_type: str
    job_facet: dict | None = None
    created_at: datetime


class LineageGraph(BaseModel):
    nodes: list[LineageNode]
    edges: list[LineageEdgeResponse]


class ImpactNode(BaseModel):
    asset_id: uuid.UUID
    name: str
    asset_type: str
    hop_distance: int


class OpenLineageDataset(RequestModel):
    namespace: str
    name: str
    facets: dict[str, Any] | None = None


class OpenLineageJob(RequestModel):
    namespace: str
    name: str
    facets: dict[str, Any] | None = None


class OpenLineageRun(RequestModel):
    runId: str
    facets: dict[str, Any] | None = None


class OpenLineageEvent(RequestModel):
    eventType: str
    eventTime: datetime
    run: OpenLineageRun
    job: OpenLineageJob
    inputs: list[OpenLineageDataset] = []
    outputs: list[OpenLineageDataset] = []


class LineageEdgeCreate(RequestModel):
    source_asset_id: uuid.UUID
    target_asset_id: uuid.UUID
    edge_type: str
    job_facet: dict | None = None
