"""Data contracts, SLA tracking, raw lineage events and asset criticality.

Revision ID: 006_platform
Revises: 005_domain
"""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "006_platform"
down_revision = "005_domain"
branch_labels = None
depends_on = None


def _id() -> sa.Column:
    return sa.Column("id", postgresql.UUID(as_uuid=True), server_default=sa.text("gen_random_uuid()"), primary_key=True)


def _timestamp(name: str, nullable: bool = False, default: bool = True) -> sa.Column:
    server_default = sa.text("now()") if default else None
    return sa.Column(name, sa.DateTime(timezone=True), server_default=server_default, nullable=nullable)


def upgrade() -> None:
    op.add_column("asset", sa.Column("criticality", sa.SmallInteger, nullable=False, server_default="2"))
    op.create_check_constraint("ck_asset_criticality", "asset", "criticality BETWEEN 1 AND 4")

    op.create_table(
        "data_contract",
        _id(),
        sa.Column("org_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("organization.id"), nullable=False),
        sa.Column(
            "asset_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("asset.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("owner", sa.String(255), nullable=False),
        sa.Column("sla_freshness_hours", sa.Float),
        sa.Column("sla_completeness_pct", sa.Float),
        sa.Column("sla_validity_pct", sa.Float),
        sa.Column("sla_trust_score_min", sa.Float),
        sa.Column("check_frequency_minutes", sa.Integer, nullable=False, server_default="15"),
        sa.Column("escalation_chain", postgresql.JSONB),
        sa.Column("is_active", sa.Boolean, nullable=False, server_default="true"),
        _timestamp("effective_from", nullable=True, default=False),
        _timestamp("effective_until", nullable=True, default=False),
        _timestamp("created_at"),
        _timestamp("updated_at"),
    )
    op.create_index("idx_data_contract_asset", "data_contract", ["asset_id"])

    op.create_table(
        "sla_breach",
        _id(),
        sa.Column(
            "contract_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("data_contract.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("breach_type", sa.String(50), nullable=False),
        sa.Column("threshold_value", sa.Float, nullable=False),
        sa.Column("actual_value", sa.Float, nullable=False),
        sa.Column("incident_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("incident.id", ondelete="SET NULL")),
        _timestamp("detected_at"),
        _timestamp("resolved_at", nullable=True, default=False),
    )
    op.create_index("idx_sla_breach_contract", "sla_breach", ["contract_id", sa.text("detected_at DESC")])

    op.create_table(
        "sla_check",
        _id(),
        sa.Column(
            "contract_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("data_contract.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("compliant", sa.Boolean, nullable=False),
        sa.Column("results", postgresql.JSONB, nullable=False),
        _timestamp("checked_at"),
    )
    op.create_index("idx_sla_check_contract", "sla_check", ["contract_id", sa.text("checked_at DESC")])

    op.create_table(
        "lineage_event",
        _id(),
        sa.Column("event_type", sa.String(20), nullable=False),
        _timestamp("event_time", default=False),
        sa.Column("run_id", sa.String(255), nullable=False),
        sa.Column("job_namespace", sa.String(500), nullable=False),
        sa.Column("job_name", sa.String(500), nullable=False),
        sa.Column("payload", postgresql.JSONB, nullable=False),
        _timestamp("received_at"),
    )
    op.create_index("idx_lineage_event_run", "lineage_event", ["run_id"])

    op.create_index("idx_lineage_edge_source", "lineage_edge", ["source_asset_id"])
    op.create_index("idx_lineage_edge_target", "lineage_edge", ["target_asset_id"])
    op.create_index("idx_classification_asset", "classification", ["asset_id"])

    # The audit trail is append-only: the database itself refuses changes.
    op.execute("""
        CREATE FUNCTION audit_event_is_append_only() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            RAISE EXCEPTION 'audit_event is append-only';
        END $$
    """)
    op.execute("""
        CREATE TRIGGER audit_event_append_only BEFORE UPDATE OR DELETE ON audit_event
        FOR EACH ROW EXECUTE FUNCTION audit_event_is_append_only()
    """)


def downgrade() -> None:
    op.execute("DROP TRIGGER audit_event_append_only ON audit_event")
    op.execute("DROP FUNCTION audit_event_is_append_only")
    op.drop_index("idx_classification_asset", table_name="classification")
    op.drop_index("idx_lineage_edge_target", table_name="lineage_edge")
    op.drop_index("idx_lineage_edge_source", table_name="lineage_edge")
    op.drop_table("lineage_event")
    op.drop_table("sla_check")
    op.drop_table("sla_breach")
    op.drop_table("data_contract")
    op.drop_constraint("ck_asset_criticality", "asset", type_="check")
    op.drop_column("asset", "criticality")
