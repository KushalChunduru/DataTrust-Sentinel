import uuid
from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.schemas.common import ORMBase, RequestModel


class DimensionWeights(RequestModel):
    completeness: float = Field(ge=0.0, le=1.0)
    accuracy: float = Field(ge=0.0, le=1.0)
    consistency: float = Field(ge=0.0, le=1.0)
    timeliness: float = Field(ge=0.0, le=1.0)
    uniqueness: float = Field(ge=0.0, le=1.0)
    validity: float = Field(ge=0.0, le=1.0)

    @model_validator(mode="after")
    def weights_sum_to_one(self) -> "DimensionWeights":
        total = self.completeness + self.accuracy + self.consistency + self.timeliness + self.uniqueness + self.validity
        if abs(total - 1.0) > 0.01:
            raise ValueError(f"Dimension weights must sum to 1.0, got {total:.4f}")
        return self


class DomainCreate(RequestModel):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "name": "Finance",
                    "owner": "finance-data@example.com",
                    "dimension_weights": {
                        "accuracy": 0.2,
                        "completeness": 0.2,
                        "consistency": 0.15,
                        "timeliness": 0.15,
                        "validity": 0.15,
                        "uniqueness": 0.15,
                    },
                }
            ]
        }
    )

    name: str = Field(max_length=255)
    owner: str = Field(max_length=255)
    description: str | None = None
    dimension_weights: DimensionWeights
    asset_ids: list[uuid.UUID] = []


class DomainUpdate(RequestModel):
    name: str | None = Field(None, max_length=255)
    owner: str | None = Field(None, max_length=255)
    description: str | None = None
    dimension_weights: DimensionWeights | None = None
    asset_ids: list[uuid.UUID] | None = None


class DomainResponse(ORMBase):
    id: uuid.UUID
    org_id: uuid.UUID
    name: str
    owner: str
    description: str | None
    dimension_weights: dict
    created_at: datetime
    updated_at: datetime
    trust_score: float | None = None
    asset_count: int = 0


class DimensionBreakdown(BaseModel):
    name: str
    weight: float
    rules_evaluated: int
    rules_passed: int
    score: float | None


class DomainAssetSummary(BaseModel):
    id: uuid.UUID
    name: str
    asset_type: str
    criticality: int
    trust_score: float | None


class TrendPoint(BaseModel):
    date: date
    trust_score: float


class DomainDetailResponse(DomainResponse):
    dimensions: list[DimensionBreakdown]
    assets: list[DomainAssetSummary] = []
    trend: list[TrendPoint] = []


class DomainHealthResponse(BaseModel):
    domain_id: uuid.UUID
    domain_name: str
    asset_count: int
    passing_rules: int
    total_rules: int
    active_anomalies: int
    avg_trust_score: float | None
    trust_score: float | None = None  # weighted by criticality, 0-100
    slo_compliance_pct: float | None = None  # None until the domain has a data contract
