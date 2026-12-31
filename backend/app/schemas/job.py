import uuid
from datetime import datetime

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
