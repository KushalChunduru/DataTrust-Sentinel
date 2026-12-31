"""A job_progress view over the job table, which already records each background job's progress.

Revision ID: 007_job_progress
Revises: 006_platform
Create Date: 2027-01-01
"""

from alembic import op

revision = "007_job_progress"
down_revision = "006_platform"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "CREATE VIEW job_progress AS SELECT id AS job_id, status, progress_percent AS progress_pct, "
        "started_at, completed_at, error_message FROM job"
    )


def downgrade() -> None:
    op.execute("DROP VIEW job_progress")
