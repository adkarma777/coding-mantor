"""sessions.hint_escalated_after_seq: hints must be earned one level at a time

Revision ID: 007
Revises: 006
Create Date: 2026-11-22
"""
from alembic import op
import sqlalchemy as sa


revision = '007'
down_revision = '006'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("sessions", sa.Column("hint_escalated_after_seq", sa.BigInteger(), nullable=True))


def downgrade() -> None:
    op.drop_column("sessions", "hint_escalated_after_seq")
