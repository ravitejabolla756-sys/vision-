"""phase10g real edge ai events

Revision ID: 20260725_01
Revises: 20250713_07
Create Date: 2026-07-25 12:00:00
"""

from __future__ import annotations

from alembic import op

revision = "20260725_01"
down_revision = "20250713_07"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        for val in ["loitering", "fall", "fire", "smoke", "fight"]:
            op.execute(f"ALTER TYPE event_type ADD VALUE IF NOT EXISTS '{val}'")
            op.execute(f"ALTER TYPE alert_rule_event_type ADD VALUE IF NOT EXISTS '{val}'")


def downgrade() -> None:
    pass
