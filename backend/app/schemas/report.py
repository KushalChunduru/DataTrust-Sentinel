import uuid
from datetime import datetime

from pydantic import BaseModel, Field

from app.schemas.common import RequestModel


class ReportRequest(RequestModel):
    asset_id: uuid.UUID
    report_type: str = Field(default="full", pattern="^(full|trust_score|anomaly_summary|profiling)$")
    format: str = Field(default="json", pattern="^(json|html|pdf)$")


class ReportResponse(BaseModel):
    id: uuid.UUID
    asset_id: uuid.UUID
    report_type: str
    format: str
    status: str
    download_url: str | None = None
    created_at: datetime


class ReportSummary(BaseModel):
    trust_score: float | None = None
    health_status: str | None = None
    total_rules: int = 0
    rules_passed: int = 0
    rules_failed: int = 0
    total_anomalies: int = 0
    open_incidents: int = 0
    profiling_stats: dict | None = None
