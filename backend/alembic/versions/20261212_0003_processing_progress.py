"""Add detailed transfer progress and source duration to processing jobs.

Revision ID: 20261212_0003
Revises: 20261211_0002
"""
from alembic import op
import sqlalchemy as sa


revision = "20261212_0003"
down_revision = "20261211_0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("processing_jobs", sa.Column("progress_stage", sa.String(length=40), server_default="pending", nullable=False))
    op.add_column("processing_jobs", sa.Column("downloaded_bytes", sa.Integer(), server_default="0", nullable=False))
    op.add_column("processing_jobs", sa.Column("total_bytes", sa.Integer(), nullable=True))
    op.add_column("processing_jobs", sa.Column("download_speed_bps", sa.Float(), nullable=True))
    op.add_column("processing_jobs", sa.Column("eta_seconds", sa.Integer(), nullable=True))
    op.add_column("processing_jobs", sa.Column("duration_seconds", sa.Float(), nullable=True))


def downgrade() -> None:
    op.drop_column("processing_jobs", "duration_seconds")
    op.drop_column("processing_jobs", "eta_seconds")
    op.drop_column("processing_jobs", "download_speed_bps")
    op.drop_column("processing_jobs", "total_bytes")
    op.drop_column("processing_jobs", "downloaded_bytes")
    op.drop_column("processing_jobs", "progress_stage")
