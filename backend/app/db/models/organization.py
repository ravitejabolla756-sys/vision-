from __future__ import annotations

from sqlalchemy import Index, Integer, String, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.db.mixins import SoftDeleteMixin, TimestampMixin, UUIDPrimaryKeyMixin


class Organization(UUIDPrimaryKeyMixin, TimestampMixin, SoftDeleteMixin, Base):
    __tablename__ = "organizations"
    __table_args__ = (
        Index(
            "uq_organizations_slug_active",
            "slug",
            unique=True,
            sqlite_where=text("deleted_at IS NULL"),
            postgresql_where=text("deleted_at IS NULL"),
        ),
    )

    name: Mapped[str] = mapped_column(String(255), nullable=False)
    slug: Mapped[str] = mapped_column(String(100), nullable=False)
    email: Mapped[str] = mapped_column(String(320), nullable=False)
    phone: Mapped[str | None] = mapped_column(String(32))
    address: Mapped[str | None] = mapped_column(String(500))
    city: Mapped[str | None] = mapped_column(String(120))
    state: Mapped[str | None] = mapped_column(String(120))
    country: Mapped[str] = mapped_column(String(2), default="IN", nullable=False)
    timezone: Mapped[str] = mapped_column(String(64), default="Asia/Kolkata", nullable=False)
    language: Mapped[str] = mapped_column(
        String(10), default="en", server_default="en", nullable=False
    )
    plan: Mapped[str] = mapped_column(String(50), default="starter", nullable=False)
    subscription_status: Mapped[str] = mapped_column(String(50), default="trial", nullable=False)
    camera_limit: Mapped[int] = mapped_column(Integer, default=4, nullable=False)

    users = relationship("User", back_populates="organization", cascade="all, delete-orphan")
    staff_invitations = relationship(
        "StaffInvitation", back_populates="organization", cascade="all, delete-orphan"
    )
    edge_devices = relationship(
        "EdgeDevice", back_populates="organization", cascade="all, delete-orphan"
    )
    cameras = relationship("Camera", back_populates="organization", cascade="all, delete-orphan")
    zones = relationship("Zone", back_populates="organization", cascade="all, delete-orphan")
    events = relationship("Event", back_populates="organization", cascade="all, delete-orphan")
    alert_rules = relationship(
        "AlertRule", back_populates="organization", cascade="all, delete-orphan"
    )
    notifications = relationship(
        "Notification", back_populates="organization", cascade="all, delete-orphan"
    )
    metric_buckets = relationship(
        "MetricBucket", back_populates="organization", cascade="all, delete-orphan"
    )
    metric_daily_rollups = relationship(
        "MetricDailyRollup", back_populates="organization", cascade="all, delete-orphan"
    )
    audit_logs = relationship(
        "AuditLog", back_populates="organization", cascade="all, delete-orphan"
    )
