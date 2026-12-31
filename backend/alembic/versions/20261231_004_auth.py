"""Refresh tokens and the five system roles.

Revision ID: 004_auth
Revises: 003
"""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "004_auth"
down_revision = "003"
branch_labels = None
depends_on = None

DEFAULT_ORG = "00000000-0000-0000-0000-000000000001"
ROLES = ("admin", "steward", "engineer", "analyst", "viewer")


def upgrade() -> None:
    op.create_table(
        "refresh_token",
        sa.Column("id", postgresql.UUID(as_uuid=True), server_default=sa.text("gen_random_uuid()"), primary_key=True),
        sa.Column(
            "user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("user.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("token_hash", sa.String(64), nullable=False, unique=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked", sa.Boolean, nullable=False, server_default="false"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
    )
    op.create_index("idx_refresh_token_user", "refresh_token", ["user_id"])

    for role in ROLES:
        op.execute(
            "INSERT INTO role (org_id, name, is_system) "
            f"VALUES ('{DEFAULT_ORG}', '{role}', true) ON CONFLICT (org_id, name) DO NOTHING"
        )


def downgrade() -> None:
    op.drop_table("refresh_token")
