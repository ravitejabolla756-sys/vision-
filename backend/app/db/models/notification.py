from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import DateTime, Enum, ForeignKey, Index, Integer, String, UniqueConstraint
from sqlalchemy import Uuid as SQLUuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.db.enums import (
    EventSeverity,
    NotificationChannel,
    NotificationDeliveryStatus,
    NotificationEvaluationStatus,
    NotificationReadStatus,
    ProviderWebhookProcessingStatus,
)
from app.db.mixins import TimestampMixin, UUIDPrimaryKeyMixin
from app.db.types import enum_values


class NotificationEvaluation(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "notification_evaluations"
    __table_args__ = (
        UniqueConstraint("event_id", name="uq_notification_evaluations_event"),
        Index(
            "ix_notification_evaluations_claim",
            "status",
            "next_attempt_at",
            "locked_at",
        ),
        Index("ix_notification_evaluations_organization_status", "organization_id", "status"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    event_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("events.id", ondelete="CASCADE"), nullable=False
    )
    status: Mapped[NotificationEvaluationStatus] = mapped_column(
        Enum(
            NotificationEvaluationStatus,
            name="notification_evaluation_status",
            values_callable=enum_values,
        ),
        default=NotificationEvaluationStatus.PENDING,
        nullable=False,
    )
    attempt_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    next_attempt_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    locked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    locked_by: Mapped[str | None] = mapped_column(String(100))
    last_error_code: Mapped[str | None] = mapped_column(String(100))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    event = relationship("Event", back_populates="notification_evaluation")


class Notification(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "notifications"
    __table_args__ = (
        UniqueConstraint(
            "organization_id",
            "event_id",
            "alert_rule_id",
            "recipient_user_id",
            name="uq_notifications_event_rule_recipient",
        ),
        Index("ix_notifications_recipient_created_at", "recipient_user_id", "created_at"),
        Index("ix_notifications_recipient_status", "recipient_user_id", "status"),
        Index("ix_notifications_organization_created_at", "organization_id", "created_at"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    event_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("events.id", ondelete="CASCADE"), nullable=False
    )
    alert_rule_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("alert_rules.id", ondelete="CASCADE"), nullable=False
    )
    recipient_user_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    title: Mapped[str] = mapped_column(String(180), nullable=False)
    body: Mapped[str] = mapped_column(String(500), nullable=False)
    severity: Mapped[EventSeverity] = mapped_column(
        Enum(EventSeverity, name="event_severity", values_callable=enum_values),
        nullable=False,
    )
    status: Mapped[NotificationReadStatus] = mapped_column(
        Enum(
            NotificationReadStatus,
            name="notification_read_status",
            values_callable=enum_values,
        ),
        default=NotificationReadStatus.UNREAD,
        nullable=False,
    )
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    idempotency_key: Mapped[str] = mapped_column(String(255), nullable=False)

    organization = relationship("Organization", back_populates="notifications")
    event = relationship("Event", back_populates="notifications")
    alert_rule = relationship("AlertRule", back_populates="notifications")
    recipient_user = relationship("User", foreign_keys=[recipient_user_id])
    deliveries = relationship(
        "NotificationDelivery", back_populates="notification", cascade="all, delete-orphan"
    )


class NotificationDelivery(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "notification_deliveries"
    __table_args__ = (
        UniqueConstraint(
            "organization_id",
            "idempotency_key",
            name="uq_notification_deliveries_idempotency",
        ),
        Index("ix_notification_deliveries_claim", "status", "next_attempt_at", "locked_at"),
        Index("ix_notification_deliveries_notification", "notification_id"),
        Index("ix_notification_deliveries_provider_message", "provider_message_id"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    notification_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("notifications.id", ondelete="CASCADE"), nullable=False
    )
    channel: Mapped[NotificationChannel] = mapped_column(
        Enum(NotificationChannel, name="notification_channel", values_callable=enum_values),
        nullable=False,
    )
    status: Mapped[NotificationDeliveryStatus] = mapped_column(
        Enum(
            NotificationDeliveryStatus,
            name="notification_delivery_status",
            values_callable=enum_values,
        ),
        default=NotificationDeliveryStatus.QUEUED,
        nullable=False,
    )
    attempt_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    next_attempt_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    locked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    locked_by: Mapped[str | None] = mapped_column(String(100))
    provider_name: Mapped[str | None] = mapped_column(String(100))
    provider_message_id: Mapped[str | None] = mapped_column(String(255))
    provider_event_status: Mapped[str | None] = mapped_column(String(100))
    last_error_code: Mapped[str | None] = mapped_column(String(100))
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    delivered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    failed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    idempotency_key: Mapped[str] = mapped_column(String(255), nullable=False)

    notification = relationship("Notification", back_populates="deliveries")


class NotificationSuppression(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "notification_suppressions"
    __table_args__ = (
        UniqueConstraint("organization_id", "idempotency_key", name="uq_suppressions_idempotency"),
        Index(
            "ix_notification_suppressions_organization_created_at", "organization_id", "created_at"
        ),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    event_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("events.id", ondelete="CASCADE"), nullable=False
    )
    alert_rule_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("alert_rules.id", ondelete="CASCADE"), nullable=False
    )
    recipient_user_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    channel: Mapped[NotificationChannel] = mapped_column(
        Enum(NotificationChannel, name="notification_channel", values_callable=enum_values),
        nullable=False,
    )
    reason_code: Mapped[str] = mapped_column(String(100), nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(255), nullable=False)


class ProviderWebhookEvent(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "provider_webhook_events"
    __table_args__ = (
        UniqueConstraint("provider_event_id", name="uq_provider_webhook_event_id"),
        Index("ix_provider_webhook_events_provider_type", "provider_type"),
    )

    provider_event_id: Mapped[str] = mapped_column(String(255), nullable=False)
    provider_type: Mapped[str] = mapped_column(String(100), nullable=False)
    processing_status: Mapped[ProviderWebhookProcessingStatus] = mapped_column(
        Enum(
            ProviderWebhookProcessingStatus,
            name="provider_webhook_processing_status",
            values_callable=enum_values,
        ),
        nullable=False,
    )
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
