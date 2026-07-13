from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import BigInteger, DateTime, Enum, ForeignKey, Index, Integer, String
from sqlalchemy import Uuid as SQLUuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.db.enums import MediaType, MediaUploadStatus
from app.db.mixins import TimestampMixin, UUIDPrimaryKeyMixin
from app.db.types import enum_values


class EventMedia(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "event_media"
    __table_args__ = (
        Index("ix_event_media_organization_event", "organization_id", "event_id"),
        Index("ix_event_media_retention_expires_at", "retention_expires_at"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    event_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("events.id", ondelete="CASCADE"), nullable=False
    )
    media_type: Mapped[MediaType] = mapped_column(
        Enum(MediaType, name="media_type", values_callable=enum_values), nullable=False
    )
    storage_key: Mapped[str] = mapped_column(String(512), nullable=False)
    mime_type: Mapped[str] = mapped_column(String(120), nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    content_type: Mapped[str | None] = mapped_column(String(120))
    expected_size_bytes: Mapped[int | None] = mapped_column(BigInteger)
    actual_size_bytes: Mapped[int | None] = mapped_column(BigInteger)
    upload_status: Mapped[MediaUploadStatus] = mapped_column(
        Enum(MediaUploadStatus, name="media_upload_status", values_callable=enum_values),
        default=MediaUploadStatus.PENDING,
        nullable=False,
    )
    uploaded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    retention_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    duration_seconds: Mapped[int | None] = mapped_column(Integer)
    checksum: Mapped[str | None] = mapped_column(String(128))
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    event = relationship("Event", back_populates="media_items")
    organization = relationship("Organization")
