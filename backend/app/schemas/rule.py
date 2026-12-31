import uuid
from datetime import datetime

from pydantic import ConfigDict, Field

from app.schemas.common import ORMBase, RequestModel


class RuleCreate(RequestModel):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "asset_id": "3fa85f64-5717-4562-b3fc-2c963f66afa6",
                    "name": "Email is present",
                    "rule_type": "not_null",
                    "severity": "high",
                    "definition": {"column": "email", "threshold": 0},
                }
            ]
        }
    )

    name: str = Field(max_length=255)
    description: str | None = None
    rule_type: str = Field(max_length=30)
    severity: str = Field(max_length=10)
    asset_id: uuid.UUID
    column_id: uuid.UUID | None = None
    parameters: dict = Field(default_factory=dict)


class RuleUpdate(RequestModel):
    name: str | None = Field(None, max_length=255)
    description: str | None = None
    severity: str | None = Field(None, max_length=10)
    parameters: dict | None = None
    enabled: bool | None = None


class RuleResponse(ORMBase):
    id: uuid.UUID
    org_id: uuid.UUID
    name: str
    description: str | None
    rule_type: str
    severity: str
    asset_id: uuid.UUID
    column_id: uuid.UUID | None
    parameters: dict
    is_auto_generated: bool
    current_version: int
    enabled: bool
    created_at: datetime
    updated_at: datetime


class ValidationRunResponse(ORMBase):
    id: uuid.UUID
    job_id: uuid.UUID
    asset_id: uuid.UUID
    total_rules: int
    passed: int
    failed: int
    error: int
    created_at: datetime


class ValidationResultResponse(ORMBase):
    id: uuid.UUID
    validation_run_id: uuid.UUID
    rule_id: uuid.UUID
    rule_version: int
    status: str
    observed_value: str | None
    expected_value: str | None
    details: dict | None
    created_at: datetime
