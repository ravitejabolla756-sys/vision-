from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import DateTime, Enum, ForeignKey, Index, String, text
from sqlalchemy import Uuid as SQLUuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.db.enums import DeviceStatus, PairingStatus
from app.db.mixins import SoftDeleteMixin, TimestampMixin, UUIDPrimaryKeyMixin


class EdgeDevice(UUIDPrimaryKeyMixin, TimestampMixin, SoftDeleteMixin, Base):
    __tablename__ = "edge_devices"
    __table_args__ = (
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
        Enum(PairingStatus, name="pairing_status"),
        default=PairingStatus.PENDING,
        nullable=False,
    )
    credential_hash: Mapped[str | None] = mapped_column(String(255))
    software_version: Mapped[str | None] = mapped_column(String(50))
    status: Mapped[DeviceStatus] = mapped_column(
        Enum(DeviceStatus, name="device_status"),
        default=DeviceStatus.OFFLINE,
        nullable=False,
    )
    last_heartbeat_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    paired_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    organization = relationship("Organization", back_populates="edge_devices")
    cameras = relationship("Camera", back_populates="edge_device", cascade="all, delete-orphan")
