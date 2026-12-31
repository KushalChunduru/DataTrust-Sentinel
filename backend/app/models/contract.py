"""Data Contract and SLA Breach models."""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UUIDPrimaryKey


class DataContract(Base, UUIDPrimaryKey, TimestampMixin):
    __tablename__ = "data_contract"

    org_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    asset_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("asset.id", ondelete="CASCADE"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    owner: Mapped[str] = mapped_column(String(255), nullable=False)
    sla_freshness_hours: Mapped[float] = mapped_column(Float, nullable=True)
    sla_completeness_pct: Mapped[float] = mapped_column(Float, nullable=True)
    sla_validity_pct: Mapped[float] = mapped_column(Float, nullable=True)
    sla_trust_score_min: Mapped[float] = mapped_column(Float, nullable=True)
    check_frequency_minutes: Mapped[int] = mapped_column(Integer, default=15)
    escalation_chain: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    effective_from: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    effective_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    breaches: Mapped[list["SLABreach"]] = relationship(back_populates="contract", cascade="all, delete-orphan")


class SLABreach(Base, UUIDPrimaryKey):
    __tablename__ = "sla_breach"

    contract_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("data_contract.id", ondelete="CASCADE"), nullable=False
    )
    breach_type: Mapped[str] = mapped_column(String(50), nullable=False)
    threshold_value: Mapped[float] = mapped_column(Float, nullable=False)
    actual_value: Mapped[float] = mapped_column(Float, nullable=False)
    incident_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    detected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    contract: Mapped[DataContract] = relationship(back_populates="breaches")


class SLACheck(Base, UUIDPrimaryKey):
    """One evaluation of a contract; the history behind compliance % and error budget."""

    __tablename__ = "sla_check"

    contract_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("data_contract.id", ondelete="CASCADE"), nullable=False
    )
    compliant: Mapped[bool] = mapped_column(Boolean, nullable=False)
    results: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    checked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
