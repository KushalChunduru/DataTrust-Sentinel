import uuid
from datetime import datetime

from pydantic import ConfigDict, Field

from app.schemas.common import ORMBase, RequestModel


class AnomalyResponse(ORMBase):
    id: uuid.UUID
    org_id: uuid.UUID
    asset_id: uuid.UUID
    column_id: uuid.UUID | None
    metric_name: str
    severity: str
    status: str
    expected_value: float | None
    actual_value: float
    deviation_sigma: float | None
    description: str | None
    incident_id: uuid.UUID | None
    model_version_id: uuid.UUID | None
    detected_at: datetime


class RelatedSchemaChange(ORMBase):
    asset_id: uuid.UUID
    change_type: str
    column_name: str
    severity: str
    detected_at: datetime


class AnomalyDetailResponse(AnomalyResponse):
    related_schema_changes: list[RelatedSchemaChange] = []


class AnomalyAcknowledge(RequestModel):
    model_config = ConfigDict(
        json_schema_extra={"examples": [{"status": "resolved", "label": "TP", "comment": "Upstream load failed"}]}
    )

    status: str = Field(default="acknowledged", pattern="^(acknowledged|resolved)$")
    label: str | None = Field(None, pattern="^(TP|FP)$")  # was it a real problem?
    comment: str | None = None


class AnomalyFeedbackCreate(RequestModel):
    label: str = Field(max_length=20)
    comment: str | None = None


class AnomalyFeedbackResponse(ORMBase):
    id: uuid.UUID
    anomaly_id: uuid.UUID
    label: str
    comment: str | None
    user_id: uuid.UUID
    created_at: datetime
