"""staff session revocation

Revision ID: 20250713_02
Revises: 20250713_01
Create Date: 2026-07-13 01:15:00
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "20250713_02"
down_revision = "20250713_01"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column("session_version", sa.Integer(), server_default="0", nullable=False),
    )


def downgrade() -> None:
    op.drop_column("users", "session_version")
