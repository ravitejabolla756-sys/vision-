"""phase 2 database foundation

Revision ID: 20250706_01
Revises:
Create Date: 2026-07-06 23:30:00
"""

from __future__ import annotations

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "20250706_01"
down_revision = None
branch_labels = None
depends_on = None

json_type = sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql")

user_role = sa.Enum("owner", "admin", "operator", "viewer", name="user_role")
user_status = sa.Enum("active", "invited", "suspended", "disabled", name="user_status")
pairing_status = sa.Enum("pending", "paired", "expired", "revoked", name="pairing_status")
device_status = sa.Enum("online", "offline", "degraded", "disabled", name="device_status")
camera_status = sa.Enum("online", "offline", "degraded", "disabled", name="camera_status")
zone_type = sa.Enum("restricted", "crowd", "generic", name="zone_type")
event_type = sa.Enum(
    "person", "intrusion", "crowd", "camera_offline", "camera_online", name="event_type"
)
event_severity = sa.Enum("low", "medium", "high", "critical", name="event_severity")
event_status = sa.Enum(
    "active", "acknowledged", "resolved", "false_positive", "archived", name="event_status"
)
media_type = sa.Enum("snapshot", "video_clip", name="media_type")
notification_channel = sa.Enum("in_app", "email", "whatsapp", name="notification_channel")
notification_status = sa.Enum(
    "queued", "processing", "sent", "delivered", "failed", "cancelled", name="notification_status"
)
alert_rule_event_type = sa.Enum(
    "person", "intrusion", "crowd", "camera_offline", "camera_online", name="alert_rule_event_type"
)


def upgrade() -> None:
    op.create_table(
        "organizations",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("slug", sa.String(length=100), nullable=False),
        sa.Column("email", sa.String(length=320), nullable=False),
        sa.Column("phone", sa.String(length=32), nullable=True),
        sa.Column("city", sa.String(length=120), nullable=True),
        sa.Column("state", sa.String(length=120), nullable=True),
        sa.Column("country", sa.String(length=2), nullable=False),
        sa.Column("timezone", sa.String(length=64), nullable=False),
        sa.Column("plan", sa.String(length=50), nullable=False),
        sa.Column("subscription_status", sa.String(length=50), nullable=False),
        sa.Column("camera_limit", sa.Integer(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_organizations")),
    )
    op.create_index(
        "uq_organizations_slug_active",
        "organizations",
        ["slug"],
        unique=True,
        sqlite_where=sa.text("deleted_at IS NULL"),
        postgresql_where=sa.text("deleted_at IS NULL"),
    )

    op.create_table(
        "users",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("email", sa.String(length=320), nullable=False),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column("first_name", sa.String(length=100), nullable=False),
        sa.Column("last_name", sa.String(length=100), nullable=False),
        sa.Column("phone", sa.String(length=32), nullable=True),
        sa.Column("role", user_role, nullable=False),
        sa.Column("status", user_status, nullable=False),
        sa.Column("email_verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_login_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            ondelete="CASCADE",
            name=op.f("fk_users_organization_id_organizations"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_users")),
    )
    op.create_index(
        "ix_users_organization_id_status", "users", ["organization_id", "status"], unique=False
    )
    op.create_index(
        "uq_users_organization_email_active",
        "users",
        ["organization_id", "email"],
        unique=True,
        sqlite_where=sa.text("deleted_at IS NULL"),
        postgresql_where=sa.text("deleted_at IS NULL"),
    )

    op.create_table(
        "edge_devices",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("device_identifier", sa.String(length=255), nullable=False),
        sa.Column("pairing_code_hash", sa.String(length=255), nullable=True),
        sa.Column("pairing_code_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("pairing_status", pairing_status, nullable=False),
        sa.Column("credential_hash", sa.String(length=255), nullable=True),
        sa.Column("software_version", sa.String(length=50), nullable=True),
        sa.Column("status", device_status, nullable=False),
        sa.Column("last_heartbeat_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("paired_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            ondelete="CASCADE",
            name=op.f("fk_edge_devices_organization_id_organizations"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_edge_devices")),
    )
    op.create_index(
        "ix_edge_devices_organization_id_status",
        "edge_devices",
        ["organization_id", "status"],
        unique=False,
    )
    op.create_index(
        "ix_edge_devices_last_heartbeat_at", "edge_devices", ["last_heartbeat_at"], unique=False
    )
    op.create_index(
        "uq_edge_devices_identifier_active",
        "edge_devices",
        ["device_identifier"],
        unique=True,
        sqlite_where=sa.text("deleted_at IS NULL"),
        postgresql_where=sa.text("deleted_at IS NULL"),
    )

    op.create_table(
        "refresh_tokens",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("token_hash", sa.String(length=255), nullable=False),
        sa.Column("token_family", sa.Uuid(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("replaced_by_id", sa.Uuid(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("ip_address", sa.String(length=45), nullable=True),
        sa.Column("user_agent", sa.String(length=512), nullable=True),
        sa.ForeignKeyConstraint(
            ["replaced_by_id"],
            ["refresh_tokens.id"],
            ondelete="SET NULL",
            name=op.f("fk_refresh_tokens_replaced_by_id_refresh_tokens"),
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            ondelete="CASCADE",
            name=op.f("fk_refresh_tokens_user_id_users"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_refresh_tokens")),
    )
    op.create_index(
        "ix_refresh_tokens_user_id_expires_at",
        "refresh_tokens",
        ["user_id", "expires_at"],
        unique=False,
    )

    op.create_table(
        "cameras",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("edge_device_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("location", sa.String(length=255), nullable=True),
        sa.Column("manufacturer", sa.String(length=100), nullable=True),
        sa.Column("model", sa.String(length=100), nullable=True),
        sa.Column("connection_type", sa.String(length=50), nullable=False),
        sa.Column("encrypted_connection_config", sa.Text(), nullable=False),
        sa.Column("status", camera_status, nullable=False),
        sa.Column("last_heartbeat_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("resolution_width", sa.Integer(), nullable=True),
        sa.Column("resolution_height", sa.Integer(), nullable=True),
        sa.Column("recording_fps", sa.Integer(), nullable=True),
        sa.Column("inference_fps", sa.Integer(), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["edge_device_id"],
            ["edge_devices.id"],
            ondelete="CASCADE",
            name=op.f("fk_cameras_edge_device_id_edge_devices"),
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            ondelete="CASCADE",
            name=op.f("fk_cameras_organization_id_organizations"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_cameras")),
    )
    op.create_index(
        "ix_cameras_organization_id_status", "cameras", ["organization_id", "status"], unique=False
    )
    op.create_index(
        "ix_cameras_edge_device_id_status", "cameras", ["edge_device_id", "status"], unique=False
    )
    op.create_index("ix_cameras_last_heartbeat_at", "cameras", ["last_heartbeat_at"], unique=False)
    op.create_index(
        "uq_cameras_organization_name_active",
        "cameras",
        ["organization_id", "name"],
        unique=True,
        sqlite_where=sa.text("deleted_at IS NULL"),
        postgresql_where=sa.text("deleted_at IS NULL"),
    )

    op.create_table(
        "zones",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("camera_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("zone_type", zone_type, nullable=False),
        sa.Column("normalized_polygon", json_type, nullable=False),
        sa.Column("intrusion_enabled", sa.Boolean(), nullable=False),
        sa.Column("crowd_enabled", sa.Boolean(), nullable=False),
        sa.Column("crowd_threshold", sa.Integer(), nullable=True),
        sa.Column("schedule_config", json_type, nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["camera_id"],
            ["cameras.id"],
            ondelete="CASCADE",
            name=op.f("fk_zones_camera_id_cameras"),
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            ondelete="CASCADE",
            name=op.f("fk_zones_organization_id_organizations"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_zones")),
    )
    op.create_index(
        "ix_zones_organization_camera", "zones", ["organization_id", "camera_id"], unique=False
    )

    op.create_table(
        "events",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("camera_id", sa.Uuid(), nullable=False),
        sa.Column("zone_id", sa.Uuid(), nullable=True),
        sa.Column("edge_event_id", sa.String(length=255), nullable=False),
        sa.Column("event_type", event_type, nullable=False),
        sa.Column("severity", event_severity, nullable=False),
        sa.Column("confidence", sa.Float(), nullable=False),
        sa.Column("status", event_status, nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("edge_received_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cloud_received_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("metadata", json_type, nullable=True),
        sa.Column("acknowledged_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("acknowledged_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("resolved_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("resolution_reason", sa.String(length=255), nullable=True),
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "confidence >= 0 AND confidence <= 1", name=op.f("ck_events_confidence_range")
        ),
        sa.ForeignKeyConstraint(
            ["acknowledged_by_user_id"],
            ["users.id"],
            ondelete="SET NULL",
            name=op.f("fk_events_acknowledged_by_user_id_users"),
        ),
        sa.ForeignKeyConstraint(
            ["camera_id"],
            ["cameras.id"],
            ondelete="CASCADE",
            name=op.f("fk_events_camera_id_cameras"),
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            ondelete="CASCADE",
            name=op.f("fk_events_organization_id_organizations"),
        ),
        sa.ForeignKeyConstraint(
            ["resolved_by_user_id"],
            ["users.id"],
            ondelete="SET NULL",
            name=op.f("fk_events_resolved_by_user_id_users"),
        ),
        sa.ForeignKeyConstraint(
            ["zone_id"], ["zones.id"], ondelete="SET NULL", name=op.f("fk_events_zone_id_zones")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_events")),
        sa.UniqueConstraint(
            "organization_id", "camera_id", "edge_event_id", name="uq_events_edge_event"
        ),
    )
    op.create_index(
        "ix_events_organization_occurred_at",
        "events",
        ["organization_id", "occurred_at"],
        unique=False,
    )
    op.create_index(
        "ix_events_camera_type_status_occurred_at",
        "events",
        ["camera_id", "event_type", "status", "occurred_at"],
        unique=False,
    )

    op.create_table(
        "event_media",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("event_id", sa.Uuid(), nullable=False),
        sa.Column("media_type", media_type, nullable=False),
        sa.Column("storage_key", sa.String(length=512), nullable=False),
        sa.Column("mime_type", sa.String(length=120), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("duration_seconds", sa.Integer(), nullable=True),
        sa.Column("checksum", sa.String(length=128), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["event_id"],
            ["events.id"],
            ondelete="CASCADE",
            name=op.f("fk_event_media_event_id_events"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_event_media")),
    )

    op.create_table(
        "alert_rules",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("event_type", alert_rule_event_type, nullable=False),
        sa.Column("minimum_confidence", sa.Float(), nullable=False),
        sa.Column("camera_id", sa.Uuid(), nullable=True),
        sa.Column("zone_id", sa.Uuid(), nullable=True),
        sa.Column("cooldown_seconds", sa.Integer(), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("created_by_user_id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "minimum_confidence >= 0 AND minimum_confidence <= 1",
            name=op.f("ck_alert_rules_minimum_confidence_range"),
        ),
        sa.ForeignKeyConstraint(
            ["camera_id"],
            ["cameras.id"],
            ondelete="SET NULL",
            name=op.f("fk_alert_rules_camera_id_cameras"),
        ),
        sa.ForeignKeyConstraint(
            ["created_by_user_id"],
            ["users.id"],
            ondelete="RESTRICT",
            name=op.f("fk_alert_rules_created_by_user_id_users"),
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            ondelete="CASCADE",
            name=op.f("fk_alert_rules_organization_id_organizations"),
        ),
        sa.ForeignKeyConstraint(
            ["zone_id"],
            ["zones.id"],
            ondelete="SET NULL",
            name=op.f("fk_alert_rules_zone_id_zones"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_alert_rules")),
    )
    op.create_index(
        "ix_alert_rules_organization_enabled",
        "alert_rules",
        ["organization_id", "enabled"],
        unique=False,
    )

    op.create_table(
        "alert_rule_recipients",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("alert_rule_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("channel", notification_channel, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["alert_rule_id"],
            ["alert_rules.id"],
            ondelete="CASCADE",
            name=op.f("fk_alert_rule_recipients_alert_rule_id_alert_rules"),
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            ondelete="CASCADE",
            name=op.f("fk_alert_rule_recipients_user_id_users"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_alert_rule_recipients")),
        sa.UniqueConstraint("alert_rule_id", "user_id", "channel", name="uq_alert_rule_recipient"),
    )

    op.create_table(
        "notifications",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("event_id", sa.Uuid(), nullable=False),
        sa.Column("alert_rule_id", sa.Uuid(), nullable=True),
        sa.Column("recipient_user_id", sa.Uuid(), nullable=False),
        sa.Column("channel", notification_channel, nullable=False),
        sa.Column("provider", sa.String(length=100), nullable=True),
        sa.Column("provider_message_id", sa.String(length=255), nullable=True),
        sa.Column("status", notification_status, nullable=False),
        sa.Column("attempt_count", sa.Integer(), nullable=False),
        sa.Column("queued_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("delivered_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("failed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("failure_reason", sa.String(length=255), nullable=True),
        sa.Column("idempotency_key", sa.String(length=255), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(
            ["alert_rule_id"],
            ["alert_rules.id"],
            ondelete="SET NULL",
            name=op.f("fk_notifications_alert_rule_id_alert_rules"),
        ),
        sa.ForeignKeyConstraint(
            ["event_id"],
            ["events.id"],
            ondelete="CASCADE",
            name=op.f("fk_notifications_event_id_events"),
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            ondelete="CASCADE",
            name=op.f("fk_notifications_organization_id_organizations"),
        ),
        sa.ForeignKeyConstraint(
            ["recipient_user_id"],
            ["users.id"],
            ondelete="CASCADE",
            name=op.f("fk_notifications_recipient_user_id_users"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_notifications")),
        sa.UniqueConstraint(
            "organization_id", "idempotency_key", name="uq_notifications_idempotency"
        ),
    )
    op.create_index(
        "ix_notifications_organization_status",
        "notifications",
        ["organization_id", "status"],
        unique=False,
    )

    op.create_table(
        "audit_logs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=True),
        sa.Column("actor_type", sa.String(length=50), nullable=False),
        sa.Column("action", sa.String(length=100), nullable=False),
        sa.Column("entity_type", sa.String(length=100), nullable=False),
        sa.Column("entity_id", sa.Uuid(), nullable=True),
        sa.Column("request_id", sa.String(length=100), nullable=False),
        sa.Column("ip_address", sa.String(length=45), nullable=True),
        sa.Column("metadata", json_type, nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            ondelete="CASCADE",
            name=op.f("fk_audit_logs_organization_id_organizations"),
        ),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], ondelete="SET NULL", name=op.f("fk_audit_logs_user_id_users")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_audit_logs")),
    )
    op.create_index(
        "ix_audit_logs_organization_created_at",
        "audit_logs",
        ["organization_id", "created_at"],
        unique=False,
    )
    op.create_index("ix_audit_logs_request_id", "audit_logs", ["request_id"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_audit_logs_request_id", table_name="audit_logs")
    op.drop_index("ix_audit_logs_organization_created_at", table_name="audit_logs")
    op.drop_table("audit_logs")
    op.drop_index("ix_notifications_organization_status", table_name="notifications")
    op.drop_table("notifications")
    op.drop_table("alert_rule_recipients")
    op.drop_index("ix_alert_rules_organization_enabled", table_name="alert_rules")
    op.drop_table("alert_rules")
    op.drop_table("event_media")
    op.drop_index("ix_events_camera_type_status_occurred_at", table_name="events")
    op.drop_index("ix_events_organization_occurred_at", table_name="events")
    op.drop_table("events")
    op.drop_index("ix_zones_organization_camera", table_name="zones")
    op.drop_table("zones")
    op.drop_index("uq_cameras_organization_name_active", table_name="cameras")
    op.drop_index("ix_cameras_last_heartbeat_at", table_name="cameras")
    op.drop_index("ix_cameras_edge_device_id_status", table_name="cameras")
    op.drop_index("ix_cameras_organization_id_status", table_name="cameras")
    op.drop_table("cameras")
    op.drop_index("ix_refresh_tokens_user_id_expires_at", table_name="refresh_tokens")
    op.drop_table("refresh_tokens")
    op.drop_index("uq_edge_devices_identifier_active", table_name="edge_devices")
    op.drop_index("ix_edge_devices_last_heartbeat_at", table_name="edge_devices")
    op.drop_index("ix_edge_devices_organization_id_status", table_name="edge_devices")
    op.drop_table("edge_devices")
    op.drop_index("uq_users_organization_email_active", table_name="users")
    op.drop_index("ix_users_organization_id_status", table_name="users")
    op.drop_table("users")
    op.drop_index("uq_organizations_slug_active", table_name="organizations")
    op.drop_table("organizations")

    bind = op.get_bind()
    for enum_name in (
        "alert_rule_event_type",
        "notification_status",
        "notification_channel",
        "media_type",
        "event_status",
        "event_severity",
        "event_type",
        "zone_type",
        "camera_status",
        "device_status",
        "pairing_status",
        "user_status",
        "user_role",
    ):
        if bind.dialect.name == "postgresql":
            sa.Enum(name=enum_name).drop(bind, checkfirst=True)
