"""phase 17 object counting camera configuration

Revision ID: 20260727_01
Revises: 20260726_04
Create Date: 2026-07-27 01:30:00
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "20260727_01"
down_revision = "20260726_04"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("cameras", sa.Column("object_counting_config", sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column("cameras", "object_counting_config")
