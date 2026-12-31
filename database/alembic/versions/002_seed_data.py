"""Seed sample data for development and testing.

Revision ID: 002
Revises: 001
Create Date: 2026-12-28
"""
from typing import Sequence, Union
from pathlib import Path

from alembic import op

revision: str = "002"
down_revision: Union[str, None] = "001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

SEED_DIR = Path(__file__).resolve().parent.parent.parent / "seed"

SEED_FILES = [
    "seed_users.sql",
    "seed_data_sources.sql",
    "seed_datasets.sql",
    "seed_quality_rules.sql",
    "seed_slo_definitions.sql",
    "seed_alert_rules.sql",
    "seed_scheduled_jobs.sql",
]


def upgrade() -> None:
    for f in SEED_FILES:
        sql = (SEED_DIR / f).read_text(encoding="utf-8")
        op.execute(sql)


def downgrade() -> None:
    op.execute("DELETE FROM scheduled_jobs")
    op.execute("DELETE FROM alert_rules")
    op.execute("DELETE FROM slo_definitions")
    op.execute("DELETE FROM quality_rules")
    op.execute("DELETE FROM datasets")
    op.execute("DELETE FROM data_sources")
    op.execute("DELETE FROM users")
