"""remember the focused problem per session

Revision ID: 009
Revises: 008
Create Date: 2026-11-22
"""
from alembic import op
import sqlalchemy as sa


revision = '009'
down_revision = '008'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("sessions", sa.Column("focused_problem", sa.String(length=10), nullable=True))


def downgrade() -> None:
    op.drop_column("sessions", "focused_problem")
