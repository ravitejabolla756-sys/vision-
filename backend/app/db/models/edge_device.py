from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    String,
    text,
)
from sqlalchemy import Uuid as SQLUuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.db.enums import DeviceStatus, PairingStatus
from app.db.mixins import SoftDeleteMixin, TimestampMixin, UUIDPrimaryKeyMixin
from app.db.types import enum_values


class EdgeDevice(UUIDPrimaryKeyMixin, TimestampMixin, SoftDeleteMixin, Base):
    __tablename__ = "edge_devices"
    __table_args__ = (
        CheckConstraint("credential_version >= 0", name="credential_version_nonnegative"),
        CheckConstraint("queue_depth IS NULL OR queue_depth >= 0", name="queue_depth_nonnegative"),
        CheckConstraint(
            "uptime_seconds IS NULL OR uptime_seconds >= 0", name="uptime_seconds_nonnegative"
        ),
        CheckConstraint("config_revision >= 0", name="edge_config_revision_nonnegative"),
        Index("ix_edge_devices_organization_id_status", "organization_id", "status"),
        Index("ix_edge_devices_last_heartbeat_at", "last_heartbeat_at"),
        Index(
            "uq_edge_devices_identifier_active",
            "device_identifier",
            unique=True,
            sqlite_where=text("deleted_at IS NULL"),
            postgresql_where=text("deleted_at IS NULL"),
        ),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    device_identifier: Mapped[str] = mapped_column(String(255), nullable=False)
    pairing_code_hash: Mapped[str | None] = mapped_column(String(255))
    pairing_code_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    pairing_status: Mapped[PairingStatus] = mapped_column(
        Enum(PairingStatus, name="pairing_status", values_callable=enum_values),
        default=PairingStatus.PENDING,
        nullable=False,
    )
    credential_hash: Mapped[str | None] = mapped_column(String(255))
    credential_version: Mapped[int] = mapped_column(
        Integer, default=0, server_default="0", nullable=False
    )
    software_version: Mapped[str | None] = mapped_column(String(50))
    platform: Mapped[str | None] = mapped_column(String(100))
    hostname: Mapped[str | None] = mapped_column(String(255))
    status: Mapped[DeviceStatus] = mapped_column(
        Enum(DeviceStatus, name="device_status", values_callable=enum_values),
        default=DeviceStatus.OFFLINE,
        nullable=False,
    )
    last_heartbeat_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_ip_address: Mapped[str | None] = mapped_column(String(45))
    uptime_seconds: Mapped[int | None] = mapped_column(BigInteger)
    queue_depth: Mapped[int | None] = mapped_column(Integer)
    health_status: Mapped[str | None] = mapped_column(String(20))
    paired_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    paired_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        SQLUuid, ForeignKey("users.id", ondelete="SET NULL")
    )
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    config_revision: Mapped[int] = mapped_column(
        Integer, default=0, server_default="0", nullable=False
    )

    organization = relationship("Organization", back_populates="edge_devices")
    paired_by_user = relationship("User", foreign_keys=[paired_by_user_id])
    cameras = relationship("Camera", back_populates="edge_device", cascade="all, delete-orphan")
