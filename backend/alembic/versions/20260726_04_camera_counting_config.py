"""camera counting-line configuration

Revision ID: 20260726_04
Revises: 20260726_03
Create Date: 2026-07-26 22:30:00
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "20260726_04"
down_revision = "20260726_03"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("cameras", sa.Column("people_intelligence_config", sa.JSON(), nullable=True))
    op.add_column("cameras", sa.Column("vehicle_intelligence_config", sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column("cameras", "vehicle_intelligence_config")
    op.drop_column("cameras", "people_intelligence_config")
