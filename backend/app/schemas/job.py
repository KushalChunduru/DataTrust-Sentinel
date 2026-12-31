import uuid
from datetime import datetime

from pydantic import BaseModel

from app.schemas.common import ORMBase


class JobResponse(ORMBase):
    id: uuid.UUID
    org_id: uuid.UUID
    job_type: str
    status: str
    progress_percent: int
    error_message: str | None
    result: dict | None
    retry_count: int
    created_at: datetime
    started_at: datetime | None
    completed_at: datetime | None


class JobStatusResponse(BaseModel):
    job_id: uuid.UUID
    job_type: str
    status: str
    progress_pct: int
    started_at: datetime | None
    completed_at: datetime | None
    error_message: str | None
