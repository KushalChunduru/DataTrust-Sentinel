import uuid
from datetime import datetime

from pydantic import ConfigDict, Field

from app.schemas.common import ORMBase, RequestModel


class IncidentCreate(RequestModel):
    model_config = ConfigDict(json_schema_extra={"examples": [{"title": "Orders feed is stale", "severity": "high"}]})

    title: str = Field(max_length=500)
    description: str | None = None
    severity: str = Field(max_length=10)
    assigned_to: uuid.UUID | None = None
    linked_anomaly_ids: list[uuid.UUID] = Field(default_factory=list)
    linked_asset_ids: list[uuid.UUID] = Field(default_factory=list)


class IncidentUpdate(RequestModel):
    title: str | None = Field(None, max_length=500)
    description: str | None = None
    severity: str | None = None
    status: str | None = None
    assigned_to: uuid.UUID | None = None
    resolution_notes: str | None = None


class IncidentResponse(ORMBase):
    id: uuid.UUID
    org_id: uuid.UUID
    title: str
    description: str | None
    severity: str
    status: str
    assigned_to: uuid.UUID | None
    linked_anomaly_ids: list[uuid.UUID]
    linked_asset_ids: list[uuid.UUID]
    resolution_notes: str | None
    created_at: datetime
    updated_at: datetime
    resolved_at: datetime | None


class IncidentEventResponse(ORMBase):
    id: uuid.UUID
    incident_id: uuid.UUID
    event_type: str
    actor_id: uuid.UUID
    payload: dict
    created_at: datetime
