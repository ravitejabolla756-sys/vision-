from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (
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
from app.db.enums import EventDataOrigin, EventSeverity, EventStatus, EventType
from app.db.mixins import TimestampMixin, UUIDPrimaryKeyMixin
from app.db.types import JSON_VARIANT, enum_values


class Event(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "events"
    __table_args__ = (
        UniqueConstraint(
            "organization_id", "camera_id", "edge_event_id", name="uq_events_edge_event"
        ),
        UniqueConstraint("edge_device_id", "edge_event_id", name="uq_events_edge_device_event"),
        CheckConstraint("confidence >= 0 AND confidence <= 1", name="confidence_range"),
        CheckConstraint(
            "data_origin IN ('live', 'demo', 'test')",
            name="event_data_origin",
        ),
        CheckConstraint(
            "(data_origin = 'demo' AND demo_session_id IS NOT NULL) OR "
            "(data_origin <> 'demo' AND demo_session_id IS NULL)",
            name="event_demo_origin_session",
        ),
        Index("ix_events_organization_occurred_at", "organization_id", "occurred_at"),
        Index(
            "ix_events_camera_type_status_occurred_at",
            "camera_id",
            "event_type",
            "status",
            "occurred_at",
        ),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    camera_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("cameras.id", ondelete="CASCADE"), nullable=False
    )
    edge_device_id: Mapped[uuid.UUID | None] = mapped_column(
        SQLUuid, ForeignKey("edge_devices.id", ondelete="CASCADE")
    )
    zone_id: Mapped[uuid.UUID | None] = mapped_column(
        SQLUuid, ForeignKey("zones.id", ondelete="SET NULL")
    )
    edge_event_id: Mapped[str] = mapped_column(String(255), nullable=False)
    data_origin: Mapped[EventDataOrigin] = mapped_column(
        Enum(EventDataOrigin, name="event_data_origin", values_callable=enum_values),
        default=EventDataOrigin.LIVE,
        server_default=EventDataOrigin.LIVE.value,
        nullable=False,
    )
    demo_session_id: Mapped[uuid.UUID | None] = mapped_column(
        SQLUuid, ForeignKey("demo_sessions.id", ondelete="RESTRICT")
    )
    event_type: Mapped[EventType] = mapped_column(
        Enum(EventType, name="event_type", values_callable=enum_values), nullable=False
    )
    severity: Mapped[EventSeverity] = mapped_column(
        Enum(EventSeverity, name="event_severity", values_callable=enum_values),
        default=EventSeverity.MEDIUM,
        nullable=False,
    )
    confidence: Mapped[float] = mapped_column(nullable=False)
    status: Mapped[EventStatus] = mapped_column(
        Enum(EventStatus, name="event_status", values_callable=enum_values),
        default=EventStatus.NEW,
        nullable=False,
    )
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    edge_detected_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    edge_received_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cloud_received_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    person_count: Mapped[int | None] = mapped_column(Integer)
    event_metadata: Mapped[dict[str, object] | None] = mapped_column("metadata", JSON_VARIANT)
    acknowledged_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        SQLUuid, ForeignKey("users.id", ondelete="SET NULL")
    )
    acknowledged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    resolved_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        SQLUuid, ForeignKey("users.id", ondelete="SET NULL")
    )
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    resolution_reason: Mapped[str | None] = mapped_column(String(255))
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    organization = relationship("Organization", back_populates="events")
    camera = relationship("Camera", back_populates="events")
    edge_device = relationship("EdgeDevice")
    zone = relationship("Zone", back_populates="events")
    media_items = relationship("EventMedia", back_populates="event", cascade="all, delete-orphan")
    actions = relationship("EventAction", back_populates="event", cascade="all, delete-orphan")
    feedback_items = relationship(
        "EventFeedback", back_populates="event", cascade="all, delete-orphan"
    )
    notifications = relationship(
        "Notification", back_populates="event", cascade="all, delete-orphan"
    )
    notification_evaluation = relationship(
        "NotificationEvaluation",
        back_populates="event",
        cascade="all, delete-orphan",
        uselist=False,
    )
