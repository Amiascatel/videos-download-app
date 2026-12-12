"""Add encrypted per-user YouTube session storage.

Revision ID: 20261211_0002
Revises: 20261211_0001
"""
from alembic import op
import sqlalchemy as sa

revision = "20261211_0002"
down_revision = "20261211_0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("youtube_session_encrypted", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("users", "youtube_session_encrypted")
