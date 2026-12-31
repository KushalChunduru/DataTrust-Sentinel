import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.common import ORMBase, RequestModel


class SensitivityLabelResponse(ORMBase):
    id: uuid.UUID
    org_id: uuid.UUID
    name: str
    category: str
    regulation: str | None
    created_at: datetime


class SensitivityLabelWithCount(SensitivityLabelResponse):
    column_count: int = 0


class ClassificationResponse(ORMBase):
    id: uuid.UUID
    asset_id: uuid.UUID
    column_id: uuid.UUID
    job_id: uuid.UUID
    label_id: uuid.UUID
    confidence: float
    engine: str
    created_at: datetime
    asset_name: str | None = None
    column_name: str | None = None
    label_name: str | None = None
    label_category: str | None = None
    detected_type: str | None = None
    sensitivity_label: str | None = None


class ClassificationScanRequest(RequestModel):
    model_config = ConfigDict(json_schema_extra={"examples": [{"asset_id": "3fa85f64-5717-4562-b3fc-2c963f66afa6"}]})

    asset_id: uuid.UUID


class ClassificationScanResponse(BaseModel):
    job_id: uuid.UUID
    status: str = "accepted"
    message: str = "Classification scan queued"


class ClassificationLabelOverride(RequestModel):
    model_config = ConfigDict(
        json_schema_extra={"examples": [{"label_id": "3fa85f64-5717-4562-b3fc-2c963f66afa6", "confidence": 1.0}]}
    )

    label_id: uuid.UUID
    confidence: float | None = Field(None, ge=0.0, le=1.0)


class ComplianceMapping(BaseModel):
    column_id: uuid.UUID
    column_name: str
    asset_name: str
    data_type_detected: str
    sensitivity_category: str
    regulations: list[str]
    handling_requirements: dict[str, list[str]] = {}
    confidence: float
