"""Data Contract schemas."""

import uuid
from datetime import datetime

from pydantic import Field

from app.schemas.common import ORMBase, RequestModel


class ContractCreate(RequestModel):
    asset_id: uuid.UUID
    name: str = Field(max_length=255)
    owner: str = Field(max_length=255)
    sla_freshness_hours: float | None = None
    sla_completeness_pct: float | None = Field(None, ge=0, le=100)
    sla_validity_pct: float | None = Field(None, ge=0, le=100)
    sla_trust_score_min: float | None = Field(None, ge=0, le=100)
    check_frequency_minutes: int = Field(15, ge=1)
    escalation_chain: dict | None = None
    is_active: bool = True
    effective_from: datetime | None = None
    effective_until: datetime | None = None


class ContractUpdate(RequestModel):
    name: str | None = Field(None, max_length=255)
    owner: str | None = Field(None, max_length=255)
    sla_freshness_hours: float | None = None
    sla_completeness_pct: float | None = Field(None, ge=0, le=100)
    sla_validity_pct: float | None = Field(None, ge=0, le=100)
    sla_trust_score_min: float | None = Field(None, ge=0, le=100)
    check_frequency_minutes: int | None = Field(None, ge=1)
    escalation_chain: dict | None = None
    is_active: bool | None = None
    effective_from: datetime | None = None
    effective_until: datetime | None = None


class ContractResponse(ORMBase):
    id: uuid.UUID
    org_id: uuid.UUID
    asset_id: uuid.UUID
    name: str
    owner: str
    sla_freshness_hours: float | None = None
    sla_completeness_pct: float | None = None
    sla_validity_pct: float | None = None
    sla_trust_score_min: float | None = None
    check_frequency_minutes: int
    escalation_chain: dict | None = None
    is_active: bool
    effective_from: datetime | None = None
    effective_until: datetime | None = None
    compliant: bool | None = None  # outcome of the latest check; None before the first
    created_at: datetime
    updated_at: datetime


class ContractComplianceResponse(ORMBase):
    contract_id: uuid.UUID
    asset_id: uuid.UUID
    contract_name: str
    freshness_ok: bool | None = None
    freshness_hours_actual: float | None = None
    freshness_hours_sla: float | None = None
    trust_score_ok: bool | None = None
    trust_score_actual: float | None = None
    trust_score_sla: float | None = None
    completeness_ok: bool | None = None
    completeness_actual: float | None = None
    validity_ok: bool | None = None
    validity_actual: float | None = None
    error_budget_pct: float | None = None  # share of the budget still unspent
    compliance_pct_30d: float = 100.0
    history: list[dict] = []
    overall_compliant: bool


class SLABreachResponse(ORMBase):
    id: uuid.UUID
    contract_id: uuid.UUID
    breach_type: str
    threshold_value: float
    actual_value: float
    incident_id: uuid.UUID | None = None
    detected_at: datetime
    resolved_at: datetime | None = None
