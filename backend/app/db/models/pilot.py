from __future__ import annotations

import uuid
from datetime import date, datetime

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Date,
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
from app.db.enums import DemoSessionStatus, PilotConversionState, PilotStatus
from app.db.mixins import TimestampMixin, UUIDPrimaryKeyMixin, utcnow
from app.db.types import JSON_VARIANT, enum_values


class PilotWorkspace(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "pilot_workspaces"
    __table_args__ = (
        UniqueConstraint("organization_id", name="uq_pilot_workspaces_organization"),
        CheckConstraint("end_date >= start_date", name="pilot_date_range"),
        Index("ix_pilot_workspaces_status_dates", "status", "start_date", "end_date"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    site_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("sites.id", ondelete="RESTRICT"), nullable=False
    )
    edge_device_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("edge_devices.id", ondelete="RESTRICT"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    status: Mapped[PilotStatus] = mapped_column(
        Enum(PilotStatus, name="pilot_status", values_callable=enum_values),
        default=PilotStatus.DRAFT,
        nullable=False,
    )
    conversion_state: Mapped[PilotConversionState] = mapped_column(
        Enum(
            PilotConversionState,
            name="pilot_conversion_state",
            values_callable=enum_values,
        ),
        default=PilotConversionState.NOT_ASSESSED,
        nullable=False,
    )
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    end_date: Mapped[date] = mapped_column(Date, nullable=False)
    enabled_detection_packs: Mapped[list[str]] = mapped_column(JSON_VARIANT, nullable=False)
    retention_policy: Mapped[dict[str, object]] = mapped_column(JSON_VARIANT, nullable=False)
    notification_policy: Mapped[dict[str, object]] = mapped_column(JSON_VARIANT, nullable=False)
    hardware_profile: Mapped[dict[str, object]] = mapped_column(JSON_VARIANT, nullable=False)
    known_limitations: Mapped[list[str]] = mapped_column(JSON_VARIANT, nullable=False)
    created_by_user_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    updated_by_user_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )

    organization = relationship("Organization")
    site = relationship("Site")
    edge_device = relationship("EdgeDevice")
    created_by_user = relationship("User", foreign_keys=[created_by_user_id])
    updated_by_user = relationship("User", foreign_keys=[updated_by_user_id])
    camera_links = relationship("PilotCamera", back_populates="pilot", cascade="all, delete-orphan")
    operator_links = relationship(
        "PilotOperator", back_populates="pilot", cascade="all, delete-orphan"
    )


class PilotCamera(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "pilot_cameras"
    __table_args__ = (
        UniqueConstraint("pilot_id", "camera_id", name="uq_pilot_cameras_pilot_camera"),
        Index("ix_pilot_cameras_organization_camera", "organization_id", "camera_id"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    pilot_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("pilot_workspaces.id", ondelete="CASCADE"), nullable=False
    )
    camera_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("cameras.id", ondelete="RESTRICT"), nullable=False
    )

    pilot = relationship("PilotWorkspace", back_populates="camera_links")
    camera = relationship("Camera")


class PilotOperator(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "pilot_operators"
    __table_args__ = (
        UniqueConstraint("pilot_id", "user_id", name="uq_pilot_operators_pilot_user"),
        Index("ix_pilot_operators_organization_user", "organization_id", "user_id"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    pilot_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("pilot_workspaces.id", ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )

    pilot = relationship("PilotWorkspace", back_populates="operator_links")
    user = relationship("User")


class PilotOperatorActivity(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "pilot_operator_activity"
    __table_args__ = (
        UniqueConstraint(
            "organization_id",
            "pilot_id",
            "user_id",
            "activity_date",
            name="uq_pilot_operator_activity_day",
        ),
        Index("ix_pilot_operator_activity_org_date", "organization_id", "activity_date"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    pilot_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("pilot_workspaces.id", ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    activity_date: Mapped[date] = mapped_column(Date, nullable=False)
    first_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
    last_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )


class PilotMissedEventFeedback(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "pilot_missed_event_feedback"
    __table_args__ = (
        Index("ix_pilot_missed_feedback_org_occurred", "organization_id", "occurred_at"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    pilot_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("pilot_workspaces.id", ondelete="CASCADE"), nullable=False
    )
    camera_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("cameras.id", ondelete="RESTRICT"), nullable=False
    )
    reported_by_user_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    detection_pack: Mapped[str] = mapped_column(String(80), nullable=False)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    context_code: Mapped[str | None] = mapped_column(String(40))


class EdgeHeartbeatSample(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "edge_heartbeat_samples"
    __table_args__ = (
        Index(
            "ix_edge_heartbeat_samples_org_device_received",
            "organization_id",
            "edge_device_id",
            "received_at",
        ),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    edge_device_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("edge_devices.id", ondelete="CASCADE"), nullable=False
    )
    received_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
    uptime_seconds: Mapped[int | None] = mapped_column(BigInteger)
    queue_depth: Mapped[int | None] = mapped_column(Integer)
    health_status: Mapped[str] = mapped_column(String(20), nullable=False)


class DemoSession(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "demo_sessions"
    __table_args__ = (
        Index("ix_demo_sessions_org_status_created", "organization_id", "status", "created_at"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    pilot_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("pilot_workspaces.id", ondelete="CASCADE"), nullable=False
    )
    site_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("sites.id", ondelete="RESTRICT"), nullable=False
    )
    edge_device_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("edge_devices.id", ondelete="RESTRICT"), nullable=False
    )
    camera_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("cameras.id", ondelete="RESTRICT"), nullable=False
    )
    approved_asset_id: Mapped[str] = mapped_column(String(120), nullable=False)
    status: Mapped[DemoSessionStatus] = mapped_column(
        Enum(DemoSessionStatus, name="demo_session_status", values_callable=enum_values),
        default=DemoSessionStatus.READY,
        nullable=False,
    )
    created_by_user_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    reset_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
