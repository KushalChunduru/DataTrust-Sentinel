import uuid
from datetime import datetime

from pydantic import field_validator, model_validator

from app.schemas.common import ORMBase


class AuditEventResponse(ORMBase):
    id: uuid.UUID
    org_id: uuid.UUID
    timestamp: datetime
    actor_id: uuid.UUID
    action: str
    resource_type: str
    resource_id: uuid.UUID
    changes: dict | None
    ip_address: str | None = None
    user_agent: str | None = None
    response_status: int | None = None
    duration_ms: int | None = None
    correlation_id: str | None = None
    prev_hash: str | None
    row_hash: str

    @field_validator("ip_address", mode="before")
    @classmethod
    def _address_text(cls, value):
        return None if value is None else str(value)

    @model_validator(mode="after")
    def _from_changes(self):
        details = self.changes or {}
        self.response_status = details.get("status")
        self.duration_ms = details.get("duration_ms")
        self.correlation_id = details.get("correlation_id")
        return self
