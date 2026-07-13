"""alert rules and notifications

Revision ID: 20250713_06
Revises: 20250713_05
Create Date: 2026-07-13 23:30:00
"""

from __future__ import annotations

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "20250713_06"
down_revision = "20250713_05"
branch_labels = None
depends_on = None


def _enum(name: str, *values: str) -> sa.Enum:
    return sa.Enum(*values, name=name).with_variant(
        postgresql.ENUM(*values, name=name, create_type=False),
        "postgresql",
    )


event_type = _enum(
    "alert_rule_event_type",
    "person",
    "intrusion",
    "crowd",
    "boundary_crossing",
    "camera_offline",
    "camera_online",
)
event_severity = _enum("event_severity", "low", "medium", "high", "critical")
notification_channel = _enum("notification_channel", "in_app", "email", "whatsapp")
notification_read_status = _enum(
    "notification_read_status",
    "unread",
    "read",
)
notification_status = _enum(
    "notification_status",
    "queued",
    "processing",
    "sent",
    "delivered",
    "failed",
    "cancelled",
)
notification_evaluation_status = _enum(
    "notification_evaluation_status",
    "pending",
    "processing",
    "completed",
    "retry",
    "failed",
)
notification_delivery_status = _enum(
    "notification_delivery_status",
    "queued",
    "processing",
    "sent",
    "delivered",
    "failed",
    "cancelled",
)
provider_webhook_processing_status = _enum(
    "provider_webhook_processing_status",
    "processed",
    "ignored",
    "failed",
)


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        postgresql.ENUM("unread", "read", name="notification_read_status").create(
            bind, checkfirst=True
        )
        postgresql.ENUM(
            "pending",
            "processing",
            "completed",
            "retry",
            "failed",
            name="notification_evaluation_status",
        ).create(bind, checkfirst=True)
        postgresql.ENUM(
            "queued",
            "processing",
            "sent",
            "delivered",
            "failed",
            "cancelled",
            name="notification_delivery_status",
        ).create(bind, checkfirst=True)
        postgresql.ENUM(
            "processed",
            "ignored",
            "failed",
            name="provider_webhook_processing_status",
        ).create(bind, checkfirst=True)

    op.drop_index("ix_notifications_organization_status", table_name="notifications")
    op.drop_table("notifications")
    op.drop_table("alert_rule_recipients")
    op.drop_index("ix_alert_rules_organization_enabled", table_name="alert_rules")
    op.drop_table("alert_rules")

    op.create_table(
        "alert_rules",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("event_type", event_type, nullable=False),
        sa.Column("minimum_severity", event_severity, nullable=True),
        sa.Column("minimum_confidence", sa.Float(), nullable=True),
        sa.Column("cooldown_seconds", sa.Integer(), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("channel_in_app", sa.Boolean(), nullable=False),
        sa.Column("channel_email", sa.Boolean(), nullable=False),
        sa.Column("created_by_user_id", sa.Uuid(), nullable=False),
        sa.Column("updated_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("deactivated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "minimum_confidence IS NULL OR (minimum_confidence >= 0 AND minimum_confidence <= 1)",
            name=op.f("ck_alert_rules_alert_rule_minimum_confidence_range"),
        ),
        sa.CheckConstraint(
            "cooldown_seconds >= 0 AND cooldown_seconds <= 86400",
            name=op.f("ck_alert_rules_alert_rule_cooldown_range"),
        ),
        sa.CheckConstraint(
            "channel_in_app OR channel_email",
            name=op.f("ck_alert_rules_alert_rule_at_least_one_channel"),
        ),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["updated_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_alert_rules")),
    )
    op.create_index(
        "ix_alert_rules_organization_enabled", "alert_rules", ["organization_id", "enabled"]
    )
    op.create_index(
        "ix_alert_rules_organization_event_type",
        "alert_rules",
        ["organization_id", "event_type"],
    )

    op.create_table(
        "alert_rule_cameras",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("alert_rule_id", sa.Uuid(), nullable=False),
        sa.Column("camera_id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["alert_rule_id"], ["alert_rules.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["camera_id"], ["cameras.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_alert_rule_cameras")),
    )
    op.create_index(
        "uq_alert_rule_cameras_rule_camera",
        "alert_rule_cameras",
        ["alert_rule_id", "camera_id"],
        unique=True,
    )
    op.create_index("ix_alert_rule_cameras_camera", "alert_rule_cameras", ["camera_id"])

    op.create_table(
        "alert_rule_zones",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("alert_rule_id", sa.Uuid(), nullable=False),
        sa.Column("zone_id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["alert_rule_id"], ["alert_rules.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["zone_id"], ["zones.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_alert_rule_zones")),
    )
    op.create_index(
        "uq_alert_rule_zones_rule_zone",
        "alert_rule_zones",
        ["alert_rule_id", "zone_id"],
        unique=True,
    )
    op.create_index("ix_alert_rule_zones_zone", "alert_rule_zones", ["zone_id"])

    op.create_table(
        "alert_rule_recipients",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("alert_rule_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["alert_rule_id"], ["alert_rules.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_alert_rule_recipients")),
    )
    op.create_index(
        "uq_alert_rule_recipients_rule_user",
        "alert_rule_recipients",
        ["alert_rule_id", "user_id"],
        unique=True,
    )
    op.create_index("ix_alert_rule_recipients_user", "alert_rule_recipients", ["user_id"])

    op.create_table(
        "notification_evaluations",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("event_id", sa.Uuid(), nullable=False),
        sa.Column("status", notification_evaluation_status, nullable=False),
        sa.Column("attempt_count", sa.Integer(), nullable=False),
        sa.Column("next_attempt_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("locked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("locked_by", sa.String(length=100), nullable=True),
        sa.Column("last_error_code", sa.String(length=100), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["event_id"], ["events.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_notification_evaluations")),
        sa.UniqueConstraint("event_id", name="uq_notification_evaluations_event"),
    )
    op.create_index(
        "ix_notification_evaluations_claim",
        "notification_evaluations",
        ["status", "next_attempt_at", "locked_at"],
    )
    op.create_index(
        "ix_notification_evaluations_organization_status",
        "notification_evaluations",
        ["organization_id", "status"],
    )

    op.create_table(
        "notifications",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("event_id", sa.Uuid(), nullable=False),
        sa.Column("alert_rule_id", sa.Uuid(), nullable=False),
        sa.Column("recipient_user_id", sa.Uuid(), nullable=False),
        sa.Column("title", sa.String(length=180), nullable=False),
        sa.Column("body", sa.String(length=500), nullable=False),
        sa.Column("severity", event_severity, nullable=False),
        sa.Column("status", notification_read_status, nullable=False),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("idempotency_key", sa.String(length=255), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["event_id"], ["events.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["alert_rule_id"], ["alert_rules.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["recipient_user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_notifications")),
        sa.UniqueConstraint(
            "organization_id",
            "event_id",
            "alert_rule_id",
            "recipient_user_id",
            name="uq_notifications_event_rule_recipient",
        ),
    )
    op.create_index(
        "ix_notifications_recipient_created_at",
        "notifications",
        ["recipient_user_id", "created_at"],
    )
    op.create_index(
        "ix_notifications_recipient_status", "notifications", ["recipient_user_id", "status"]
    )
    op.create_index(
        "ix_notifications_organization_created_at",
        "notifications",
        ["organization_id", "created_at"],
    )

    op.create_table(
        "notification_deliveries",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("notification_id", sa.Uuid(), nullable=False),
        sa.Column("channel", notification_channel, nullable=False),
        sa.Column("status", notification_delivery_status, nullable=False),
        sa.Column("attempt_count", sa.Integer(), nullable=False),
        sa.Column("next_attempt_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("locked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("locked_by", sa.String(length=100), nullable=True),
        sa.Column("provider_name", sa.String(length=100), nullable=True),
        sa.Column("provider_message_id", sa.String(length=255), nullable=True),
        sa.Column("provider_event_status", sa.String(length=100), nullable=True),
        sa.Column("last_error_code", sa.String(length=100), nullable=True),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("delivered_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("failed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("idempotency_key", sa.String(length=255), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["notification_id"], ["notifications.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_notification_deliveries")),
        sa.UniqueConstraint(
            "organization_id",
            "idempotency_key",
            name="uq_notification_deliveries_idempotency",
        ),
    )
    op.create_index(
        "ix_notification_deliveries_claim",
        "notification_deliveries",
        ["status", "next_attempt_at", "locked_at"],
    )
    op.create_index(
        "ix_notification_deliveries_notification", "notification_deliveries", ["notification_id"]
    )
    op.create_index(
        "ix_notification_deliveries_provider_message",
        "notification_deliveries",
        ["provider_message_id"],
    )

    op.create_table(
        "notification_suppressions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("event_id", sa.Uuid(), nullable=False),
        sa.Column("alert_rule_id", sa.Uuid(), nullable=False),
        sa.Column("recipient_user_id", sa.Uuid(), nullable=False),
        sa.Column("channel", notification_channel, nullable=False),
        sa.Column("reason_code", sa.String(length=100), nullable=False),
        sa.Column("idempotency_key", sa.String(length=255), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["event_id"], ["events.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["alert_rule_id"], ["alert_rules.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["recipient_user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_notification_suppressions")),
        sa.UniqueConstraint(
            "organization_id", "idempotency_key", name="uq_suppressions_idempotency"
        ),
    )
    op.create_index(
        "ix_notification_suppressions_organization_created_at",
        "notification_suppressions",
        ["organization_id", "created_at"],
    )

    op.create_table(
        "provider_webhook_events",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("provider_event_id", sa.String(length=255), nullable=False),
        sa.Column("provider_type", sa.String(length=100), nullable=False),
        sa.Column("processing_status", provider_webhook_processing_status, nullable=False),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("processed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_provider_webhook_events")),
        sa.UniqueConstraint("provider_event_id", name="uq_provider_webhook_event_id"),
    )
    op.create_index(
        "ix_provider_webhook_events_provider_type",
        "provider_webhook_events",
        ["provider_type"],
    )


def downgrade() -> None:
    op.drop_index("ix_provider_webhook_events_provider_type", table_name="provider_webhook_events")
    op.drop_table("provider_webhook_events")
    op.drop_index(
        "ix_notification_suppressions_organization_created_at",
        table_name="notification_suppressions",
    )
    op.drop_table("notification_suppressions")
    op.drop_index(
        "ix_notification_deliveries_provider_message", table_name="notification_deliveries"
    )
    op.drop_index("ix_notification_deliveries_notification", table_name="notification_deliveries")
    op.drop_index("ix_notification_deliveries_claim", table_name="notification_deliveries")
    op.drop_table("notification_deliveries")
    op.drop_index("ix_notifications_organization_created_at", table_name="notifications")
    op.drop_index("ix_notifications_recipient_status", table_name="notifications")
    op.drop_index("ix_notifications_recipient_created_at", table_name="notifications")
    op.drop_table("notifications")
    op.drop_index(
        "ix_notification_evaluations_organization_status",
        table_name="notification_evaluations",
    )
    op.drop_index("ix_notification_evaluations_claim", table_name="notification_evaluations")
    op.drop_table("notification_evaluations")
    op.drop_index("ix_alert_rule_recipients_user", table_name="alert_rule_recipients")
    op.drop_index("uq_alert_rule_recipients_rule_user", table_name="alert_rule_recipients")
    op.drop_table("alert_rule_recipients")
    op.drop_index("ix_alert_rule_zones_zone", table_name="alert_rule_zones")
    op.drop_index("uq_alert_rule_zones_rule_zone", table_name="alert_rule_zones")
    op.drop_table("alert_rule_zones")
    op.drop_index("ix_alert_rule_cameras_camera", table_name="alert_rule_cameras")
    op.drop_index("uq_alert_rule_cameras_rule_camera", table_name="alert_rule_cameras")
    op.drop_table("alert_rule_cameras")
    op.drop_index("ix_alert_rules_organization_event_type", table_name="alert_rules")
    op.drop_index("ix_alert_rules_organization_enabled", table_name="alert_rules")
    op.drop_table("alert_rules")

    op.create_table(
        "alert_rules",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("event_type", event_type, nullable=False),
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
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["camera_id"], ["cameras.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["zone_id"], ["zones.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_alert_rules")),
    )
    op.create_index(
        "ix_alert_rules_organization_enabled", "alert_rules", ["organization_id", "enabled"]
    )
    op.create_table(
        "alert_rule_recipients",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("alert_rule_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("channel", notification_channel, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["alert_rule_id"], ["alert_rules.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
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
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["event_id"], ["events.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["alert_rule_id"], ["alert_rules.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["recipient_user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_notifications")),
        sa.UniqueConstraint(
            "organization_id",
            "idempotency_key",
            name="uq_notifications_idempotency",
        ),
    )
    op.create_index(
        "ix_notifications_organization_status", "notifications", ["organization_id", "status"]
    )

    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        postgresql.ENUM(name="provider_webhook_processing_status").drop(bind, checkfirst=True)
        postgresql.ENUM(name="notification_delivery_status").drop(bind, checkfirst=True)
        postgresql.ENUM(name="notification_evaluation_status").drop(bind, checkfirst=True)
        postgresql.ENUM(name="notification_read_status").drop(bind, checkfirst=True)
