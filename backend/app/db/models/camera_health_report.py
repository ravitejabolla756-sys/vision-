from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import DateTime, Enum, Float, ForeignKey, Index, Integer, String
from sqlalchemy import Uuid as SQLUuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.db.enums import CameraStatus
from app.db.mixins import TimestampMixin, UUIDPrimaryKeyMixin
from app.db.types import JSON_VARIANT, enum_values


class CameraHealthReport(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "camera_health_reports"
    __table_args__ = (
        Index(
            "ix_camera_health_reports_camera_received_at",
            "camera_id",
            "received_at",
        ),
        Index(
            "ix_camera_health_reports_org_received_at",
            "organization_id",
            "received_at",
        ),
        Index(
            "uq_camera_health_reports_org_report",
            "organization_id",
            "id",
            unique=True,
        ),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    camera_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("cameras.id", ondelete="CASCADE"), nullable=False
    )
    edge_device_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("edge_devices.id", ondelete="CASCADE"), nullable=False
    )
    status: Mapped[CameraStatus] = mapped_column(
        Enum(CameraStatus, name="camera_status", values_callable=enum_values), nullable=False
    )
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    edge_observed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    observed_fps: Mapped[float | None] = mapped_column(Float)
    latency_ms: Mapped[int | None] = mapped_column(Integer)
    packet_loss_percent: Mapped[float | None] = mapped_column(Float)
    error_code: Mapped[str | None] = mapped_column(String(100))
    error_summary: Mapped[str | None] = mapped_column(String(255))
    safe_metadata: Mapped[dict[str, object] | None] = mapped_column(JSON_VARIANT)

    camera = relationship("Camera", back_populates="health_reports")
    edge_device = relationship("EdgeDevice")
    organization = relationship("Organization")
