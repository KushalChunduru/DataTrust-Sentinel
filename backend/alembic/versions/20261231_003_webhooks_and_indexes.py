"""Add webhook tables and performance indexes.

Revision ID: 003
Revises: 002
Create Date: 2026-12-31
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID

from alembic import op

revision: str = "003"
down_revision: str | None = "002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Webhook table
    op.create_table(
        "webhook",
        sa.Column("id", UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("org_id", UUID(as_uuid=True), sa.ForeignKey("organization.id"), nullable=False),
        sa.Column("url", sa.String(2048), nullable=False),
        sa.Column("secret", sa.String(255), nullable=False),
        sa.Column("event_types", ARRAY(sa.String(50)), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )

    # Webhook delivery table
    op.create_table(
        "webhook_delivery",
        sa.Column("id", UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("webhook_id", UUID(as_uuid=True), sa.ForeignKey("webhook.id", ondelete="CASCADE"), nullable=False),
        sa.Column("event_type", sa.String(50), nullable=False),
        sa.Column("status_code", sa.SmallInteger(), nullable=True),
        sa.Column("success", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("request_body", JSONB, nullable=True),
        sa.Column("response_body", sa.String(), nullable=True),
        sa.Column("error", sa.String(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )

    # Performance indexes
    op.create_index("idx_anomaly_asset_created", "anomaly", ["asset_id", sa.text("detected_at DESC")])
    op.create_index("idx_validation_result_rule_created", "validation_result", ["rule_id", sa.text("created_at DESC")])
    op.create_index(
        "idx_metric_value_asset_metric", "metric_value", ["asset_id", "metric_def_id", sa.text("measured_at DESC")]
    )
    op.create_index("idx_audit_event_timestamp", "audit_event", [sa.text("timestamp DESC")])
    op.create_index("idx_webhook_delivery_webhook", "webhook_delivery", ["webhook_id", sa.text("created_at DESC")])
    op.create_index("idx_alert_delivery_channel", "alert_delivery", ["channel_id", sa.text("created_at DESC")])


def downgrade() -> None:
    op.drop_index("idx_alert_delivery_channel", table_name="alert_delivery")
    op.drop_index("idx_webhook_delivery_webhook", table_name="webhook_delivery")
    op.drop_index("idx_audit_event_timestamp", table_name="audit_event")
    op.drop_index("idx_metric_value_asset_metric", table_name="metric_value")
    op.drop_index("idx_validation_result_rule_created", table_name="validation_result")
    op.drop_index("idx_anomaly_asset_created", table_name="anomaly")
    op.drop_table("webhook_delivery")
    op.drop_table("webhook")
