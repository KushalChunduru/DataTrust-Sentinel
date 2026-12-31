import uuid
from datetime import datetime

from pydantic import Field

from app.schemas.common import ORMBase, RequestModel


class AssetCreate(RequestModel):
    source_id: uuid.UUID
    name: str = Field(max_length=500)
    fully_qualified_name: str = Field(max_length=1000)
    asset_type: str = Field(max_length=20)
    description: str | None = None
    domain: str | None = Field(None, max_length=255)
    tags: list[str] = Field(default_factory=list)


class AssetUpdate(RequestModel):
    description: str | None = None
    domain: str | None = None
    tags: list[str] | None = None
    owner_id: uuid.UUID | None = None
    criticality: int | None = Field(None, ge=1, le=4)


class AssetResponse(ORMBase):
    id: uuid.UUID
    source_id: uuid.UUID
    name: str
    fully_qualified_name: str
    asset_type: str
    description: str | None
    row_count: int | None
    size_bytes: int | None
    tags: list[str]
    domain: str | None
    owner_id: uuid.UUID | None
    freshness_status: str
    quality_score: float | None
    criticality: int = 2
    created_at: datetime
    updated_at: datetime


class ColumnResponse(ORMBase):
    id: uuid.UUID
    asset_id: uuid.UUID
    name: str
    data_type: str
    ordinal_position: int
    is_nullable: bool
    is_primary_key: bool
    description: str | None
    sensitivity_label: str | None
    tags: list[str]
    created_at: datetime


class SchemaChangeSummary(ORMBase):
    id: uuid.UUID
    asset_id: uuid.UUID
    asset_name: str
    change_type: str
    column_name: str | None
    previous_value: str | None
    current_value: str | None
    severity: str
    detected_at: datetime
    acknowledged_at: datetime | None
