"""Persist the browser-facing output filename for each processed file.

Revision ID: 20261212_0004
Revises: 20261212_0003
"""
from alembic import op
import sqlalchemy as sa


revision = "20261212_0004"
down_revision = "20261212_0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("file_records", sa.Column("download_filename", sa.String(length=255), nullable=True))


def downgrade() -> None:
    op.drop_column("file_records", "download_filename")
