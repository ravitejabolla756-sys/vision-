from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy import Uuid as SQLUuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.db.enums import EventType, NotificationChannel
from app.db.mixins import SoftDeleteMixin, TimestampMixin, UUIDPrimaryKeyMixin, utcnow


class AlertRule(UUIDPrimaryKeyMixin, TimestampMixin, SoftDeleteMixin, Base):
    __tablename__ = "alert_rules"
    __table_args__ = (
        CheckConstraint(
            "minimum_confidence >= 0 AND minimum_confidence <= 1", name="minimum_confidence_range"
        ),
        Index("ix_alert_rules_organization_enabled", "organization_id", "enabled"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    event_type: Mapped[EventType] = mapped_column(
        Enum(EventType, name="alert_rule_event_type"), nullable=False
    )
    minimum_confidence: Mapped[float] = mapped_column(nullable=False, default=0.5)
    camera_id: Mapped[uuid.UUID | None] = mapped_column(
        SQLUuid, ForeignKey("cameras.id", ondelete="SET NULL")
    )
    zone_id: Mapped[uuid.UUID | None] = mapped_column(
        SQLUuid, ForeignKey("zones.id", ondelete="SET NULL")
    )
    cooldown_seconds: Mapped[int] = mapped_column(Integer, default=60, nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_by_user_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )

    organization = relationship("Organization", back_populates="alert_rules")
    zone = relationship("Zone", back_populates="alert_rules")
    created_by_user = relationship("User", back_populates="created_alert_rules")
    recipients = relationship(
        "AlertRuleRecipient", back_populates="alert_rule", cascade="all, delete-orphan"
    )
    notifications = relationship("Notification", back_populates="alert_rule")


class AlertRuleRecipient(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "alert_rule_recipients"
    __table_args__ = (
        UniqueConstraint("alert_rule_id", "user_id", "channel", name="uq_alert_rule_recipient"),
    )

    alert_rule_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("alert_rules.id", ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    channel: Mapped[NotificationChannel] = mapped_column(
        Enum(NotificationChannel, name="notification_channel"),
        nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )

    alert_rule = relationship("AlertRule", back_populates="recipients")
    user = relationship("User", back_populates="alert_rule_recipients")
