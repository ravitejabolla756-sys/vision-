from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import DateTime, Enum, Float, ForeignKey, Index, Integer, String, Text, text
from sqlalchemy import Uuid as SQLUuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.db.enums import CameraStatus
from app.db.mixins import SoftDeleteMixin, TimestampMixin, UUIDPrimaryKeyMixin
from app.db.types import JSON_VARIANT, enum_values


class Camera(UUIDPrimaryKeyMixin, TimestampMixin, SoftDeleteMixin, Base):
    __tablename__ = "cameras"
    __table_args__ = (
        Index("ix_cameras_organization_id_status", "organization_id", "status"),
        Index("ix_cameras_edge_device_id_status", "edge_device_id", "status"),
        Index("ix_cameras_last_heartbeat_at", "last_heartbeat_at"),
        Index(
            "uq_cameras_organization_name_active",
            "organization_id",
            "name",
            unique=True,
            sqlite_where=text("deleted_at IS NULL"),
            postgresql_where=text("deleted_at IS NULL"),
        ),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    edge_device_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("edge_devices.id", ondelete="CASCADE"), nullable=False
    )
    site_id: Mapped[uuid.UUID | None] = mapped_column(
        SQLUuid, ForeignKey("sites.id", ondelete="SET NULL")
    )
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        SQLUuid, ForeignKey("users.id", ondelete="SET NULL")
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    location: Mapped[str | None] = mapped_column(String(255))
    location_name: Mapped[str | None] = mapped_column(String(255))
    manufacturer: Mapped[str | None] = mapped_column(String(100))
    model: Mapped[str | None] = mapped_column(String(100))
    serial_fingerprint: Mapped[str | None] = mapped_column(String(128))
    connection_type: Mapped[str | None] = mapped_column(String(50))
    encrypted_connection_config: Mapped[str | None] = mapped_column(Text)
    enabled: Mapped[bool] = mapped_column(default=True, server_default="1", nullable=False)
    status: Mapped[CameraStatus] = mapped_column(
        Enum(CameraStatus, name="camera_status", values_callable=enum_values),
        default=CameraStatus.PENDING,
        nullable=False,
    )
    last_heartbeat_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_health_report_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_error_code: Mapped[str | None] = mapped_column(String(100))
    last_error_summary: Mapped[str | None] = mapped_column(String(255))
    latest_observed_fps: Mapped[float | None] = mapped_column(Float)
    latest_latency_ms: Mapped[int | None] = mapped_column(Integer)
    latest_packet_loss_percent: Mapped[float | None] = mapped_column(Float)
    deactivated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    resolution_width: Mapped[int | None] = mapped_column(Integer)
    resolution_height: Mapped[int | None] = mapped_column(Integer)
    recording_fps: Mapped[int | None] = mapped_column(Integer)
    inference_fps: Mapped[int | None] = mapped_column(Integer)
    people_intelligence_config: Mapped[dict[str, object] | None] = mapped_column(JSON_VARIANT)
    vehicle_intelligence_config: Mapped[dict[str, object] | None] = mapped_column(JSON_VARIANT)
    object_counting_config: Mapped[dict[str, object] | None] = mapped_column(JSON_VARIANT)

    organization = relationship("Organization", back_populates="cameras")
    edge_device = relationship("EdgeDevice", back_populates="cameras")
    site = relationship("Site")
    created_by_user = relationship("User", foreign_keys=[created_by_user_id])
    health_reports = relationship(
        "CameraHealthReport", back_populates="camera", cascade="all, delete-orphan"
    )
    zones = relationship("Zone", back_populates="camera", cascade="all, delete-orphan")
    events = relationship("Event", back_populates="camera", cascade="all, delete-orphan")
    metric_buckets = relationship(
        "MetricBucket", back_populates="camera", cascade="all, delete-orphan"
    )
