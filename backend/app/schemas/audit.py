import uuid
from datetime import datetime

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
    prev_hash: str | None
    row_hash: str
