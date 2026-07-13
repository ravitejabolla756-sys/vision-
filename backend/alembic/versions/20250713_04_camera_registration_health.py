"""camera registration and health monitoring

Revision ID: 20250713_04
Revises: 20250713_03
Create Date: 2026-07-13 18:00:00
"""

from __future__ import annotations

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "20250713_04"
down_revision = "20250713_03"
branch_labels = None
depends_on = None

json_type = sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql")
camera_status_type = sa.Enum(
    "pending",
    "online",
    "degraded",
    "offline",
    "error",
    "disabled",
    name="camera_status",
).with_variant(
    postgresql.ENUM(
        "pending",
        "online",
        "degraded",
        "offline",
        "error",
        "disabled",
        name="camera_status",
        create_type=False,
    ),
    "postgresql",
)


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute("ALTER TYPE camera_status ADD VALUE IF NOT EXISTS 'pending'")
        op.execute("ALTER TYPE camera_status ADD VALUE IF NOT EXISTS 'error'")
        op.execute("ALTER TYPE zone_type ADD VALUE IF NOT EXISTS 'entry_exit'")

    with op.batch_alter_table("edge_devices") as batch_op:
        batch_op.add_column(
            sa.Column("config_revision", sa.Integer(), server_default="0", nullable=False)
        )
        batch_op.create_check_constraint(
            op.f("ck_edge_devices_edge_config_revision_nonnegative"),
            "config_revision >= 0",
        )

    with op.batch_alter_table("cameras") as batch_op:
        batch_op.add_column(sa.Column("created_by_user_id", sa.Uuid(), nullable=True))
        batch_op.add_column(sa.Column("location_name", sa.String(length=255), nullable=True))
        batch_op.add_column(sa.Column("serial_fingerprint", sa.String(length=128), nullable=True))
        batch_op.add_column(
            sa.Column("enabled", sa.Boolean(), server_default=sa.true(), nullable=False)
        )
        batch_op.add_column(sa.Column("last_health_report_at", sa.DateTime(timezone=True)))
        batch_op.add_column(sa.Column("last_error_code", sa.String(length=100)))
        batch_op.add_column(sa.Column("last_error_summary", sa.String(length=255)))
        batch_op.add_column(sa.Column("latest_observed_fps", sa.Float()))
        batch_op.add_column(sa.Column("latest_latency_ms", sa.Integer()))
        batch_op.add_column(sa.Column("latest_packet_loss_percent", sa.Float()))
        batch_op.add_column(sa.Column("deactivated_at", sa.DateTime(timezone=True)))
        batch_op.alter_column("connection_type", existing_type=sa.String(length=50), nullable=True)
        batch_op.alter_column("encrypted_connection_config", existing_type=sa.Text(), nullable=True)
        batch_op.create_foreign_key(
            op.f("fk_cameras_created_by_user_id_users"),
            "users",
            ["created_by_user_id"],
            ["id"],
            ondelete="SET NULL",
        )
        batch_op.create_index(
            "ix_cameras_organization_enabled",
            ["organization_id", "enabled"],
            unique=False,
        )
        batch_op.create_index(
            "ix_cameras_edge_device_enabled",
            ["edge_device_id", "enabled"],
            unique=False,
        )

    op.create_table(
        "camera_health_reports",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("camera_id", sa.Uuid(), nullable=False),
        sa.Column("edge_device_id", sa.Uuid(), nullable=False),
        sa.Column("status", camera_status_type, nullable=False),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("edge_observed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("observed_fps", sa.Float(), nullable=True),
        sa.Column("latency_ms", sa.Integer(), nullable=True),
        sa.Column("packet_loss_percent", sa.Float(), nullable=True),
        sa.Column("error_code", sa.String(length=100), nullable=True),
        sa.Column("error_summary", sa.String(length=255), nullable=True),
        sa.Column("safe_metadata", json_type, nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(
            ["camera_id"],
            ["cameras.id"],
            ondelete="CASCADE",
            name=op.f("fk_camera_health_reports_camera_id_cameras"),
        ),
        sa.ForeignKeyConstraint(
            ["edge_device_id"],
            ["edge_devices.id"],
            ondelete="CASCADE",
            name=op.f("fk_camera_health_reports_edge_device_id_edge_devices"),
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            ondelete="CASCADE",
            name=op.f("fk_camera_health_reports_organization_id_organizations"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_camera_health_reports")),
    )
    op.create_index(
        "ix_camera_health_reports_camera_received_at",
        "camera_health_reports",
        ["camera_id", "received_at"],
    )
    op.create_index(
        "ix_camera_health_reports_org_received_at",
        "camera_health_reports",
        ["organization_id", "received_at"],
    )
    op.create_index(
        "uq_camera_health_reports_org_report",
        "camera_health_reports",
        ["organization_id", "id"],
        unique=True,
    )
    op.create_index(
        "uq_zones_camera_name_active",
        "zones",
        ["camera_id", "name"],
        unique=True,
        sqlite_where=sa.text("deleted_at IS NULL"),
        postgresql_where=sa.text("deleted_at IS NULL"),
    )


def downgrade() -> None:
    op.drop_index("uq_zones_camera_name_active", table_name="zones")
    op.drop_index("uq_camera_health_reports_org_report", table_name="camera_health_reports")
    op.drop_index("ix_camera_health_reports_org_received_at", table_name="camera_health_reports")
    op.drop_index("ix_camera_health_reports_camera_received_at", table_name="camera_health_reports")
    op.drop_table("camera_health_reports")

    with op.batch_alter_table("cameras") as batch_op:
        batch_op.drop_index("ix_cameras_edge_device_enabled")
        batch_op.drop_index("ix_cameras_organization_enabled")
        batch_op.drop_constraint(op.f("fk_cameras_created_by_user_id_users"), type_="foreignkey")
        batch_op.alter_column(
            "encrypted_connection_config", existing_type=sa.Text(), nullable=False
        )
        batch_op.alter_column("connection_type", existing_type=sa.String(length=50), nullable=False)
        for column_name in (
            "deactivated_at",
            "latest_packet_loss_percent",
            "latest_latency_ms",
            "latest_observed_fps",
            "last_error_summary",
            "last_error_code",
            "last_health_report_at",
            "enabled",
            "serial_fingerprint",
            "location_name",
            "created_by_user_id",
        ):
            batch_op.drop_column(column_name)

    with op.batch_alter_table("edge_devices") as batch_op:
        batch_op.drop_constraint(
            op.f("ck_edge_devices_edge_config_revision_nonnegative"), type_="check"
        )
        batch_op.drop_column("config_revision")
