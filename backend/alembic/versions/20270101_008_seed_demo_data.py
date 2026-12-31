"""Load the demonstration data set, only when DTS_SEED_DEMO_DATA=true.

Revision ID: 008_demo_data
Revises: 007_job_progress
Create Date: 2027-01-01
"""

import os
import subprocess
import sys
from pathlib import Path

from alembic import op

revision = "008_demo_data"
down_revision = "007_job_progress"
branch_labels = None
depends_on = None


def upgrade() -> None:
    if os.environ.get("DTS_SEED_DEMO_DATA", "").lower() != "true":
        return
    # The seed script uses its own connection, so the schema has to be committed first.
    with op.get_context().autocommit_block():
        subprocess.run([sys.executable, "-m", "scripts.seed_data"], cwd=Path(__file__).parents[2], check=True)


def downgrade() -> None:
    """Demo rows are left in place: they cannot be told apart from data added since."""
