"""Initial schema: all tables, indexes, views, functions, triggers.

Revision ID: 001
Revises: None
Create Date: 2026-12-28
"""
from typing import Sequence, Union
from pathlib import Path

from alembic import op

revision: str = "001"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

SCHEMA_DIR = Path(__file__).resolve().parent.parent.parent / "schema"


def _run_sql_file(filename: str) -> None:
    sql = (SCHEMA_DIR / filename).read_text(encoding="utf-8")
    op.execute(sql)


def upgrade() -> None:
    _run_sql_file("001_tables.sql")
    _run_sql_file("002_indexes.sql")
    _run_sql_file("003_views.sql")
    _run_sql_file("004_functions.sql")


def downgrade() -> None:
    op.execute("DROP VIEW IF EXISTS v_profiling_trends CASCADE")
    op.execute("DROP VIEW IF EXISTS v_alert_summary CASCADE")
    op.execute("DROP VIEW IF EXISTS v_slo_status CASCADE")
    op.execute("DROP VIEW IF EXISTS v_active_incidents CASCADE")
    op.execute("DROP VIEW IF EXISTS v_domain_summary CASCADE")
    op.execute("DROP VIEW IF EXISTS v_dataset_health CASCADE")
    op.execute("DROP VIEW IF EXISTS v_latest_trust_scores CASCADE")

    op.execute("DROP FUNCTION IF EXISTS fn_check_slo_compliance CASCADE")
    op.execute("DROP FUNCTION IF EXISTS fn_update_domain_scores CASCADE")
    op.execute("DROP FUNCTION IF EXISTS fn_audit_trigger CASCADE")
    op.execute("DROP FUNCTION IF EXISTS fn_compute_trust_score CASCADE")
    op.execute("DROP FUNCTION IF EXISTS fn_set_updated_at CASCADE")

    tables = [
        "classification_results", "classification_scans",
        "audit_log", "lineage_edges", "lineage_nodes",
        "alerts", "alert_rules", "report_schedules", "reports",
        "job_runs", "scheduled_jobs", "slo_definitions",
        "incident_events", "incidents",
        "domain_trust_scores",
        "trust_score_history",
        "trust_score_history_2025_01", "trust_score_history_2025_02",
        "trust_score_history_2025_03", "trust_score_history_2025_04",
        "trust_score_history_2025_05", "trust_score_history_2025_06",
        "trust_score_history_2025_07", "trust_score_history_2025_08",
        "trust_score_history_2025_09", "trust_score_history_2025_10",
        "trust_score_history_2025_11", "trust_score_history_2025_12",
        "trust_score_history_2026_01", "trust_score_history_2026_02",
        "trust_score_history_2026_03", "trust_score_history_2026_04",
        "trust_score_history_2026_05", "trust_score_history_2026_06",
        "trust_score_history_2026_07", "trust_score_history_2026_08",
        "trust_score_history_2026_09", "trust_score_history_2026_10",
        "trust_score_history_2026_11", "trust_score_history_2026_12",
        "trust_scores",
        "anomalies", "rule_results", "quality_rules",
        "schema_snapshots", "profiling_results", "profiling_runs",
        "dataset_columns", "datasets", "data_sources", "users",
    ]
    for t in tables:
        op.execute(f"DROP TABLE IF EXISTS {t} CASCADE")

    enums = [
        "user_role", "source_type", "source_status", "domain_type",
        "sensitivity_level", "run_status", "rule_type", "severity_level",
        "anomaly_type", "anomaly_status", "incident_status",
        "incident_event_type", "slo_metric", "slo_period", "job_type",
        "report_type", "report_format", "alert_operator", "alert_metric",
        "alert_status", "lineage_node_type", "audit_action",
        "profiling_metric", "pii_type", "scan_status",
    ]
    for e in enums:
        op.execute(f"DROP TYPE IF EXISTS {e} CASCADE")
