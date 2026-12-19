"""add detection jobs

Revision ID: d7f8c1a2b3e4
Revises: 65d04170fe0f
Create Date: 2026-12-19 10:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "d7f8c1a2b3e4"
down_revision: Union[str, Sequence[str], None] = "65d04170fe0f"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "detection_jobs",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("event_id", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="pending"),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("max_attempts", sa.Integer(), nullable=False, server_default="5"),
        sa.Column("available_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("locked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("locked_by", sa.String(length=100), nullable=True),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("status IN ('pending', 'processing', 'completed', 'failed')", name="ck_detection_jobs_status"),
        sa.CheckConstraint("attempts >= 0", name="ck_detection_jobs_attempts_nonnegative"),
        sa.CheckConstraint("max_attempts > 0", name="ck_detection_jobs_max_attempts_positive"),
        sa.ForeignKeyConstraint(["event_id"], ["events.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("event_id", name="uq_detection_jobs_event_id"),
    )
    op.create_index("ix_detection_jobs_status_available_at", "detection_jobs", ["status", "available_at"], unique=False)
    op.create_index("ix_detection_jobs_status_locked_at", "detection_jobs", ["status", "locked_at"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_detection_jobs_status_locked_at", table_name="detection_jobs")
    op.drop_index("ix_detection_jobs_status_available_at", table_name="detection_jobs")
    op.drop_table("detection_jobs")
