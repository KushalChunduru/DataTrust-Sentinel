import uuid
from datetime import datetime

from pydantic import ConfigDict, Field, field_serializer

from app.logging_config import redact
from app.schemas.common import ORMBase, RequestModel


class SourceCreate(RequestModel):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "name": "Sales warehouse",
                    "source_type": "postgresql",
                    "connection_config": {
                        "host": "db.internal",
                        "database": "sales",
                        "user": "reader",
                        "password_env": "DTS_SOURCE_SALES_PASSWORD",
                    },
                }
            ]
        }
    )

    name: str = Field(max_length=255)
    description: str | None = None
    source_type: str = Field(max_length=50)
    connection_params: dict = Field(default_factory=dict)


class SourceUpdate(RequestModel):
    name: str | None = Field(None, max_length=255)
    description: str | None = None
    source_type: str | None = Field(None, max_length=50)
    connection_params: dict | None = None
    status: str | None = Field(None, max_length=20)


class SourceResponse(ORMBase):
    id: uuid.UUID
    org_id: uuid.UUID
    name: str
    description: str | None
    source_type: str
    connection_params: dict
    status: str
    last_scan_at: datetime | None
    created_at: datetime
    updated_at: datetime

    @field_serializer("connection_params")
    def _hide_secrets(self, value: dict) -> dict:
        return dict(redact({k: v for k, v in value.items() if k != "path"})) | (
            {"path": value["path"]} if "path" in value else {}
        )
