import uuid
from datetime import datetime

from pydantic import Field

from app.schemas.common import ORMBase, RequestModel


class MonitorCreate(RequestModel):
    name: str = Field(max_length=255)
    description: str | None = None
    asset_id: uuid.UUID
    cron_expression: str = Field(max_length=100)
    monitor_type: str = Field(max_length=20)
    configuration: dict = Field(default_factory=dict)
    alert_channel_ids: list[uuid.UUID] = Field(default_factory=list)


class MonitorUpdate(RequestModel):
    name: str | None = Field(None, max_length=255)
    description: str | None = None
    cron_expression: str | None = Field(None, max_length=100)
    configuration: dict | None = None
    alert_channel_ids: list[uuid.UUID] | None = None
    enabled: bool | None = None


class MonitorResponse(ORMBase):
    id: uuid.UUID
    org_id: uuid.UUID
    name: str
    description: str | None
    asset_id: uuid.UUID
    cron_expression: str
    monitor_type: str
    configuration: dict
    alert_channel_ids: list[uuid.UUID]
    enabled: bool
    last_run_at: datetime | None
    next_run_at: datetime | None
    created_at: datetime
    updated_at: datetime
