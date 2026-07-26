"""vehicle intelligence pack enum values

Revision ID: 20260726_01
Revises: 20260725_01
Create Date: 2026-07-26 12:00:00
"""

from __future__ import annotations

from alembic import op

revision = "20260726_01"
down_revision = "20260725_01"
branch_labels = None
depends_on = None

VEHICLE_EVENT_TYPES = (
    "vehicle_count",
    "vehicle_count_threshold",
    "wrong_direction_candidate",
    "stopped_vehicle_candidate",
    "parking_occupancy",
    "congestion_candidate",
    "restricted_vehicle_candidate",
)

TRAFFIC_ZONE_TYPES = (
    "road_lane",
    "entry_gate",
    "exit_gate",
    "parking_zone",
    "no_stop",
    "restricted_vehicle",
)


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        for value in VEHICLE_EVENT_TYPES:
            op.execute(f"ALTER TYPE event_type ADD VALUE IF NOT EXISTS '{value}'")
            op.execute(f"ALTER TYPE alert_rule_event_type ADD VALUE IF NOT EXISTS '{value}'")
        for value in TRAFFIC_ZONE_TYPES:
            op.execute(f"ALTER TYPE zone_type ADD VALUE IF NOT EXISTS '{value}'")


def downgrade() -> None:
    pass
