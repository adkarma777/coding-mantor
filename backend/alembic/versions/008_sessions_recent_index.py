"""index for keyset pagination of recent sessions

Revision ID: 008
Revises: 007
Create Date: 2026-11-22
"""
from alembic import op


revision = '008'
down_revision = '007'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_index("ix_sessions_user_id_updated_at_id", "sessions", ["user_id", "updated_at", "id"])


def downgrade() -> None:
    op.drop_index("ix_sessions_user_id_updated_at_id", table_name="sessions")
