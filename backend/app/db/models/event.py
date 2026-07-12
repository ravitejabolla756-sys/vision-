from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, Enum, ForeignKey, Index, String, UniqueConstraint
from sqlalchemy import Uuid as SQLUuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.db.enums import EventSeverity, EventStatus, EventType
from app.db.mixins import UUIDPrimaryKeyMixin, utcnow
from app.db.types import JSON_VARIANT


class Event(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "events"
    __table_args__ = (
        UniqueConstraint(
            "organization_id", "camera_id", "edge_event_id", name="uq_events_edge_event"
        ),
        CheckConstraint("confidence >= 0 AND confidence <= 1", name="confidence_range"),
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
    zone_id: Mapped[uuid.UUID | None] = mapped_column(
        SQLUuid, ForeignKey("zones.id", ondelete="SET NULL")
    )
    edge_event_id: Mapped[str] = mapped_column(String(255), nullable=False)
    event_type: Mapped[EventType] = mapped_column(
        Enum(EventType, name="event_type"), nullable=False
    )
    severity: Mapped[EventSeverity] = mapped_column(
        Enum(EventSeverity, name="event_severity"),
        default=EventSeverity.MEDIUM,
        nullable=False,
    )
    confidence: Mapped[float] = mapped_column(nullable=False)
    status: Mapped[EventStatus] = mapped_column(
        Enum(EventStatus, name="event_status"),
        default=EventStatus.ACTIVE,
        nullable=False,
    )
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    edge_received_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cloud_received_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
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
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )

    organization = relationship("Organization", back_populates="events")
    camera = relationship("Camera", back_populates="events")
    zone = relationship("Zone", back_populates="events")
    media_items = relationship("EventMedia", back_populates="event", cascade="all, delete-orphan")
    notifications = relationship(
        "Notification", back_populates="event", cascade="all, delete-orphan"
    )
