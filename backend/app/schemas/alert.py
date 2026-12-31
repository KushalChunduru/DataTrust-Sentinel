import uuid
from datetime import datetime

from pydantic import Field, field_serializer

from app.schemas.common import ORMBase, RequestModel


class AlertChannelCreate(RequestModel):
    name: str = Field(max_length=255)
    channel_type: str = Field(pattern="^(email|slack|teams|pagerduty)$")
    configuration: dict = Field(default_factory=dict)
    severity_filter: list[str] | None = None


class AlertChannelUpdate(RequestModel):
    name: str | None = Field(None, max_length=255)
    configuration: dict | None = None
    enabled: bool | None = None
    severity_filter: list[str] | None = None


class AlertChannelResponse(ORMBase):
    id: uuid.UUID
    org_id: uuid.UUID
    name: str
    channel_type: str
    configuration: dict
    enabled: bool
    created_at: datetime
    updated_at: datetime

    @field_serializer("configuration")
    def _hide_secrets(self, value: dict) -> dict:
        # Webhook URLs and routing keys are credentials: anyone holding them can post alerts.
        return {k: "***" if k in ("webhook_url", "routing_key") else v for k, v in value.items()}


class AlertDeliveryResponse(ORMBase):
    id: uuid.UUID
    channel_id: uuid.UUID
    anomaly_id: uuid.UUID | None
    incident_id: uuid.UUID | None
    status: str
    attempts: int
    last_error: str | None
    sent_at: datetime | None
    created_at: datetime
