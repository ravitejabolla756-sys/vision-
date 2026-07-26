"""pilot operations, measured usage, and isolated demo sessions

Revision ID: 20260726_03
Revises: 20260726_02
Create Date: 2026-07-26 18:00:00
"""

from __future__ import annotations

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "20260726_03"
down_revision = "20260726_02"
branch_labels = None
depends_on = None

PILOT_STATUS_VALUES = ("draft", "scheduled", "active", "paused", "completed", "cancelled")
CONVERSION_VALUES = (
    "not_assessed",
    "evaluating",
    "extension_requested",
    "converted",
    "not_converted",
)
DEMO_STATUS_VALUES = ("ready", "running", "completed", "reset")
EVENT_ORIGIN_VALUES = ("live", "demo", "test")
_ENUMS = (
    ("pilot_status", PILOT_STATUS_VALUES),
    ("pilot_conversion_state", CONVERSION_VALUES),
    ("demo_session_status", DEMO_STATUS_VALUES),
    ("event_data_origin", EVENT_ORIGIN_VALUES),
)


def _enum(name: str, values: tuple[str, ...]) -> sa.types.TypeEngine[object]:
    return sa.Enum(*values, name=name, create_constraint=False).with_variant(
        postgresql.ENUM(*values, name=name, create_type=False), "postgresql"
    )


pilot_status = _enum("pilot_status", PILOT_STATUS_VALUES)
pilot_conversion_state = _enum("pilot_conversion_state", CONVERSION_VALUES)
demo_session_status = _enum("demo_session_status", DEMO_STATUS_VALUES)
event_data_origin = _enum("event_data_origin", EVENT_ORIGIN_VALUES)


def _timestamps() -> list[sa.Column[object]]:
    return [
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    ]


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        for enum_name, values in _ENUMS:
            postgresql.ENUM(*values, name=enum_name).create(bind, checkfirst=True)

    op.create_table(
        "pilot_workspaces",
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("site_id", sa.Uuid(), nullable=False),
        sa.Column("edge_device_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("status", pilot_status, nullable=False),
        sa.Column("conversion_state", pilot_conversion_state, nullable=False),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("end_date", sa.Date(), nullable=False),
        sa.Column("enabled_detection_packs", sa.JSON(), nullable=False),
        sa.Column("retention_policy", sa.JSON(), nullable=False),
        sa.Column("notification_policy", sa.JSON(), nullable=False),
        sa.Column("hardware_profile", sa.JSON(), nullable=False),
        sa.Column("known_limitations", sa.JSON(), nullable=False),
        sa.Column("created_by_user_id", sa.Uuid(), nullable=False),
        sa.Column("updated_by_user_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        *_timestamps(),
        sa.CheckConstraint("end_date >= start_date", name="ck_pilot_workspaces_pilot_date_range"),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["site_id"], ["sites.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["edge_device_id"], ["edge_devices.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["updated_by_user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("organization_id", name="uq_pilot_workspaces_organization"),
    )
    op.create_index(
        "ix_pilot_workspaces_status_dates",
        "pilot_workspaces",
        ["status", "start_date", "end_date"],
    )
    op.create_table(
        "pilot_cameras",
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("pilot_id", sa.Uuid(), nullable=False),
        sa.Column("camera_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        *_timestamps(),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["pilot_id"], ["pilot_workspaces.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["camera_id"], ["cameras.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("pilot_id", "camera_id", name="uq_pilot_cameras_pilot_camera"),
    )
    op.create_index(
        "ix_pilot_cameras_organization_camera",
        "pilot_cameras",
        ["organization_id", "camera_id"],
    )
    op.create_table(
        "pilot_operators",
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("pilot_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        *_timestamps(),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["pilot_id"], ["pilot_workspaces.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("pilot_id", "user_id", name="uq_pilot_operators_pilot_user"),
    )
    op.create_index(
        "ix_pilot_operators_organization_user",
        "pilot_operators",
        ["organization_id", "user_id"],
    )
    op.create_table(
        "pilot_operator_activity",
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("pilot_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("activity_date", sa.Date(), nullable=False),
        sa.Column("first_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["pilot_id"], ["pilot_workspaces.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "organization_id",
            "pilot_id",
            "user_id",
            "activity_date",
            name="uq_pilot_operator_activity_day",
        ),
    )
    op.create_index(
        "ix_pilot_operator_activity_org_date",
        "pilot_operator_activity",
        ["organization_id", "activity_date"],
    )
    op.create_table(
        "pilot_missed_event_feedback",
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("pilot_id", sa.Uuid(), nullable=False),
        sa.Column("camera_id", sa.Uuid(), nullable=False),
        sa.Column("reported_by_user_id", sa.Uuid(), nullable=False),
        sa.Column("detection_pack", sa.String(length=80), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("context_code", sa.String(length=40), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        *_timestamps(),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["pilot_id"], ["pilot_workspaces.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["camera_id"], ["cameras.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["reported_by_user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_pilot_missed_feedback_org_occurred",
        "pilot_missed_event_feedback",
        ["organization_id", "occurred_at"],
    )
    op.create_table(
        "edge_heartbeat_samples",
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("edge_device_id", sa.Uuid(), nullable=False),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("uptime_seconds", sa.BigInteger(), nullable=True),
        sa.Column("queue_depth", sa.Integer(), nullable=True),
        sa.Column("health_status", sa.String(length=20), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["edge_device_id"], ["edge_devices.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_edge_heartbeat_samples_org_device_received",
        "edge_heartbeat_samples",
        ["organization_id", "edge_device_id", "received_at"],
    )
    op.create_table(
        "demo_sessions",
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("pilot_id", sa.Uuid(), nullable=False),
        sa.Column("site_id", sa.Uuid(), nullable=False),
        sa.Column("edge_device_id", sa.Uuid(), nullable=False),
        sa.Column("camera_id", sa.Uuid(), nullable=False),
        sa.Column("approved_asset_id", sa.String(length=120), nullable=False),
        sa.Column("status", demo_session_status, nullable=False),
        sa.Column("created_by_user_id", sa.Uuid(), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("reset_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        *_timestamps(),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["pilot_id"], ["pilot_workspaces.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["site_id"], ["sites.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["edge_device_id"], ["edge_devices.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["camera_id"], ["cameras.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_demo_sessions_org_status_created",
        "demo_sessions",
        ["organization_id", "status", "created_at"],
    )
    with op.batch_alter_table("events") as batch:
        batch.add_column(
            sa.Column(
                "data_origin",
                event_data_origin,
                server_default="live",
                nullable=False,
            )
        )
        batch.add_column(sa.Column("demo_session_id", sa.Uuid(), nullable=True))
        batch.create_check_constraint(
            "ck_events_event_data_origin",
            "data_origin IN ('live', 'demo', 'test')",
        )
        batch.create_foreign_key(
            "fk_events_demo_session_id_demo_sessions",
            "demo_sessions",
            ["demo_session_id"],
            ["id"],
            ondelete="RESTRICT",
        )
        batch.create_check_constraint(
            "ck_events_event_demo_origin_session",
            "(data_origin = 'demo' AND demo_session_id IS NOT NULL) OR "
            "(data_origin <> 'demo' AND demo_session_id IS NULL)",
        )


def downgrade() -> None:
    with op.batch_alter_table("events") as batch:
        batch.drop_constraint("ck_events_event_demo_origin_session", type_="check")
        batch.drop_constraint("ck_events_event_data_origin", type_="check")
        batch.drop_constraint("fk_events_demo_session_id_demo_sessions", type_="foreignkey")
        batch.drop_column("demo_session_id")
        batch.drop_column("data_origin")
    op.drop_index("ix_demo_sessions_org_status_created", table_name="demo_sessions")
    op.drop_table("demo_sessions")
    op.drop_index(
        "ix_edge_heartbeat_samples_org_device_received", table_name="edge_heartbeat_samples"
    )
    op.drop_table("edge_heartbeat_samples")
    op.drop_index("ix_pilot_missed_feedback_org_occurred", table_name="pilot_missed_event_feedback")
    op.drop_table("pilot_missed_event_feedback")
    op.drop_index("ix_pilot_operator_activity_org_date", table_name="pilot_operator_activity")
    op.drop_table("pilot_operator_activity")
    op.drop_index("ix_pilot_operators_organization_user", table_name="pilot_operators")
    op.drop_table("pilot_operators")
    op.drop_index("ix_pilot_cameras_organization_camera", table_name="pilot_cameras")
    op.drop_table("pilot_cameras")
    op.drop_index("ix_pilot_workspaces_status_dates", table_name="pilot_workspaces")
    op.drop_table("pilot_workspaces")

    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        for enum_name, values in reversed(_ENUMS):
            postgresql.ENUM(*values, name=enum_name).drop(bind, checkfirst=True)
