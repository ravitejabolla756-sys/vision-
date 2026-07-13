from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import Boolean, CheckConstraint, DateTime, Enum, ForeignKey, Index, Integer, String
from sqlalchemy import Uuid as SQLUuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.db.enums import EventSeverity, EventType
from app.db.mixins import SoftDeleteMixin, TimestampMixin, UUIDPrimaryKeyMixin, utcnow
from app.db.types import enum_values


class AlertRule(UUIDPrimaryKeyMixin, TimestampMixin, SoftDeleteMixin, Base):
    __tablename__ = "alert_rules"
    __table_args__ = (
        CheckConstraint(
            "minimum_confidence IS NULL OR (minimum_confidence >= 0 AND minimum_confidence <= 1)",
            name="alert_rule_minimum_confidence_range",
        ),
        CheckConstraint(
            "cooldown_seconds >= 0 AND cooldown_seconds <= 86400",
            name="alert_rule_cooldown_range",
        ),
        CheckConstraint(
            "channel_in_app OR channel_email",
            name="alert_rule_at_least_one_channel",
        ),
        Index("ix_alert_rules_organization_enabled", "organization_id", "enabled"),
        Index("ix_alert_rules_organization_event_type", "organization_id", "event_type"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    event_type: Mapped[EventType] = mapped_column(
        Enum(EventType, name="alert_rule_event_type", values_callable=enum_values),
        nullable=False,
    )
    minimum_severity: Mapped[EventSeverity | None] = mapped_column(
        Enum(EventSeverity, name="event_severity", values_callable=enum_values)
    )
    minimum_confidence: Mapped[float | None] = mapped_column()
    cooldown_seconds: Mapped[int] = mapped_column(Integer, default=60, nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    channel_in_app: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    channel_email: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by_user_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    updated_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        SQLUuid, ForeignKey("users.id", ondelete="SET NULL")
    )
    deactivated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    organization = relationship("Organization", back_populates="alert_rules")
    created_by_user = relationship(
        "User", foreign_keys=[created_by_user_id], back_populates="created_alert_rules"
    )
    updated_by_user = relationship("User", foreign_keys=[updated_by_user_id])
    cameras = relationship(
        "AlertRuleCamera", back_populates="alert_rule", cascade="all, delete-orphan"
    )
    zones = relationship("AlertRuleZone", back_populates="alert_rule", cascade="all, delete-orphan")
    recipients = relationship(
        "AlertRuleRecipient", back_populates="alert_rule", cascade="all, delete-orphan"
    )
    notifications = relationship("Notification", back_populates="alert_rule")


class AlertRuleCamera(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "alert_rule_cameras"
    __table_args__ = (
        Index("uq_alert_rule_cameras_rule_camera", "alert_rule_id", "camera_id", unique=True),
        Index("ix_alert_rule_cameras_camera", "camera_id"),
    )

    alert_rule_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("alert_rules.id", ondelete="CASCADE"), nullable=False
    )
    camera_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("cameras.id", ondelete="CASCADE"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )

    alert_rule = relationship("AlertRule", back_populates="cameras")
    camera = relationship("Camera")


class AlertRuleZone(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "alert_rule_zones"
    __table_args__ = (
        Index("uq_alert_rule_zones_rule_zone", "alert_rule_id", "zone_id", unique=True),
        Index("ix_alert_rule_zones_zone", "zone_id"),
    )

    alert_rule_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("alert_rules.id", ondelete="CASCADE"), nullable=False
    )
    zone_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("zones.id", ondelete="CASCADE"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )

    alert_rule = relationship("AlertRule", back_populates="zones")
    zone = relationship("Zone")


class AlertRuleRecipient(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "alert_rule_recipients"
    __table_args__ = (
        Index("uq_alert_rule_recipients_rule_user", "alert_rule_id", "user_id", unique=True),
        Index("ix_alert_rule_recipients_user", "user_id"),
    )

    alert_rule_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("alert_rules.id", ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )

    alert_rule = relationship("AlertRule", back_populates="recipients")
    user = relationship("User", back_populates="alert_rule_recipients")
