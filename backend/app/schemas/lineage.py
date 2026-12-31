import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, computed_field

from app.schemas.common import ORMBase, RequestModel


class LineageNode(BaseModel):
    id: uuid.UUID
    name: str
    fully_qualified_name: str
    asset_type: str
    quality_score: float | None = None
    trust_score: float | None = None  # 0-100
    domain: str | None = None


class LineageEdgeResponse(ORMBase):
    id: uuid.UUID
    source_asset_id: uuid.UUID
    target_asset_id: uuid.UUID
    edge_type: str
    job_facet: dict | None = None
    created_at: datetime

    def _job(self) -> dict:
        return (self.job_facet or {}).get("job") or {}

    @computed_field
    def job_name(self) -> str | None:
        return self._job().get("name")

    @computed_field
    def job_namespace(self) -> str | None:
        return self._job().get("namespace")

    @computed_field
    def facets(self) -> dict | None:
        return self._job().get("facets")


class LineageGraph(BaseModel):
    nodes: list[LineageNode]
    edges: list[LineageEdgeResponse]


class ImpactNode(BaseModel):
    asset_id: uuid.UUID
    name: str
    asset_type: str
    hop_distance: int


class OpenLineageDataset(RequestModel):
    namespace: str = Field(max_length=500)
    name: str = Field(max_length=500)
    facets: dict[str, Any] | None = None


class OpenLineageJob(RequestModel):
    namespace: str = Field(max_length=500)
    name: str = Field(max_length=500)
    facets: dict[str, Any] | None = None


class OpenLineageRun(RequestModel):
    runId: str = Field(max_length=255)
    facets: dict[str, Any] | None = None


class OpenLineageEvent(RequestModel):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "eventType": "COMPLETE",
                    "eventTime": "2026-01-15T10:00:00Z",
                    "run": {"runId": "3fa85f64-5717-4562-b3fc-2c963f66afa6"},
                    "job": {"namespace": "etl", "name": "load_orders"},
                    "inputs": [{"namespace": "prod", "name": "public.orders"}],
                    "outputs": [{"namespace": "prod", "name": "public.fact_orders"}],
                }
            ]
        }
    )

    eventType: str = Field(pattern="^(START|RUNNING|COMPLETE|ABORT|FAIL|OTHER)$")
    eventTime: datetime
    run: OpenLineageRun
    job: OpenLineageJob
    inputs: list[OpenLineageDataset] = Field(default_factory=list, max_length=200)
    outputs: list[OpenLineageDataset] = Field(default_factory=list, max_length=200)


class LineageIngestResponse(BaseModel):
    event_id: uuid.UUID
    created_edges: int
    updated_edges: int
    unresolved_datasets: list[str]


class LineageEdgeCreate(RequestModel):
    source_asset_id: uuid.UUID
    target_asset_id: uuid.UUID
    edge_type: str
    job_facet: dict | None = None
