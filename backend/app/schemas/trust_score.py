import uuid
from datetime import datetime

from pydantic import BaseModel, Field

from app.schemas.common import ORMBase


class DimensionScore(BaseModel):
    dimension: str
    score: float = Field(ge=0, le=100)
    weight: float = Field(ge=0, le=1)


class TrustScoreResponse(BaseModel):
    asset_id: uuid.UUID
    overall_score: float = Field(ge=0, le=100)
    health_status: str
    dimensions: list[DimensionScore]
    computed_at: datetime


class TrustScoreHistoryPoint(BaseModel):
    score: float
    measured_at: datetime


class TrustScoreHistoryResponse(BaseModel):
    asset_id: uuid.UUID
    history: list[TrustScoreHistoryPoint]
