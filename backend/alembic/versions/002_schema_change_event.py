"""Add schema_change_event table

Revision ID: 002
Revises: 001
Create Date: 2026-12-31
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "002"
down_revision: str | None = "001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "schema_change_event",
        sa.Column("id", postgresql.UUID(as_uuid=True), server_default=sa.text("gen_random_uuid()"), primary_key=True),
        sa.Column(
            "asset_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("asset.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("detected_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("change_type", sa.String(30), nullable=False),
        sa.Column("column_name", sa.String(500), nullable=False),
        sa.Column("previous_value", sa.String, nullable=True),
        sa.Column("current_value", sa.String, nullable=True),
        sa.Column("severity", sa.String(20), nullable=False),
        sa.Column("schema_hash", sa.String(64), nullable=True),
        sa.Column("profiling_run_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("acknowledged_by", postgresql.UUID(as_uuid=True), sa.ForeignKey("user.id"), nullable=True),
        sa.Column("acknowledged_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_schema_change_event_asset_id", "schema_change_event", ["asset_id"])
    op.create_index("ix_schema_change_event_detected_at", "schema_change_event", ["detected_at"])


def downgrade() -> None:
    op.drop_index("ix_schema_change_event_detected_at")
    op.drop_index("ix_schema_change_event_asset_id")
    op.drop_table("schema_change_event")
