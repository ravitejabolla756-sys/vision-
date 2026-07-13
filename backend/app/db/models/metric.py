from __future__ import annotations

import uuid
from datetime import date, datetime

from sqlalchemy import CheckConstraint, Date, DateTime, Enum, ForeignKey, Index, Integer, String
from sqlalchemy import Uuid as SQLUuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.db.enums import MetricType
from app.db.mixins import TimestampMixin, UUIDPrimaryKeyMixin
from app.db.types import enum_values


class MetricBucket(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "metric_buckets"
    __table_args__ = (
        CheckConstraint("bucket_seconds > 0", name="metric_bucket_seconds_positive"),
        CheckConstraint("value >= 0", name="metric_value_nonnegative"),
        CheckConstraint("sample_count > 0", name="metric_sample_count_positive"),
        CheckConstraint(
            "minimum_value IS NULL OR minimum_value >= 0",
            name="metric_minimum_nonnegative",
        ),
        CheckConstraint(
            "maximum_value IS NULL OR maximum_value >= 0",
            name="metric_maximum_nonnegative",
        ),
        CheckConstraint("last_value IS NULL OR last_value >= 0", name="metric_last_nonnegative"),
        CheckConstraint(
            "minimum_value IS NULL OR maximum_value IS NULL OR minimum_value <= maximum_value",
            name="metric_minimum_lte_maximum",
        ),
        Index(
            "uq_metric_buckets_edge_idempotency",
            "edge_device_id",
            "edge_idempotency_key",
            unique=True,
        ),
        Index(
            "uq_metric_buckets_logical_bucket",
            "edge_device_id",
            "logical_key",
            unique=True,
        ),
        Index("ix_metric_buckets_org_time", "organization_id", "bucket_start"),
        Index(
            "ix_metric_buckets_source_type_time",
            "organization_id",
            "camera_id",
            "zone_id",
            "metric_type",
            "bucket_start",
        ),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    edge_device_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("edge_devices.id", ondelete="CASCADE"), nullable=False
    )
    camera_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("cameras.id", ondelete="CASCADE"), nullable=False
    )
    zone_id: Mapped[uuid.UUID | None] = mapped_column(
        SQLUuid, ForeignKey("zones.id", ondelete="CASCADE")
    )
    metric_type: Mapped[MetricType] = mapped_column(
        Enum(MetricType, name="metric_type", values_callable=enum_values), nullable=False
    )
    bucket_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    bucket_seconds: Mapped[int] = mapped_column(Integer, nullable=False)
    value: Mapped[int] = mapped_column(Integer, nullable=False)
    minimum_value: Mapped[int | None] = mapped_column(Integer)
    maximum_value: Mapped[int | None] = mapped_column(Integer)
    last_value: Mapped[int | None] = mapped_column(Integer)
    sample_count: Mapped[int] = mapped_column(Integer, nullable=False)
    edge_idempotency_key: Mapped[str] = mapped_column(String(255), nullable=False)
    logical_key: Mapped[str] = mapped_column(String(255), nullable=False)
    payload_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    rolled_up_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    organization = relationship("Organization", back_populates="metric_buckets")
    edge_device = relationship("EdgeDevice")
    camera = relationship("Camera", back_populates="metric_buckets")
    zone = relationship("Zone", back_populates="metric_buckets")


class MetricDailyRollup(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "metric_daily_rollups"
    __table_args__ = (
        Index(
            "uq_metric_daily_rollups_logical",
            "organization_id",
            "camera_id",
            "zone_id",
            "metric_type",
            "local_date",
            "timezone",
            unique=True,
        ),
        Index("ix_metric_daily_rollups_org_date", "organization_id", "local_date"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    camera_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("cameras.id", ondelete="CASCADE"), nullable=False
    )
    zone_id: Mapped[uuid.UUID | None] = mapped_column(
        SQLUuid, ForeignKey("zones.id", ondelete="CASCADE")
    )
    metric_type: Mapped[MetricType] = mapped_column(
        Enum(MetricType, name="metric_type", values_callable=enum_values), nullable=False
    )
    local_date: Mapped[date] = mapped_column(Date, nullable=False)
    timezone: Mapped[str] = mapped_column(String(64), nullable=False)
    average_value: Mapped[int | None] = mapped_column(Integer)
    peak_value: Mapped[int | None] = mapped_column(Integer)
    latest_value: Mapped[int | None] = mapped_column(Integer)
    total_value: Mapped[int | None] = mapped_column(Integer)
    sample_count: Mapped[int] = mapped_column(Integer, nullable=False)
    bucket_count: Mapped[int] = mapped_column(Integer, nullable=False)
    first_bucket_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    last_bucket_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    generated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    organization = relationship("Organization", back_populates="metric_daily_rollups")
    camera = relationship("Camera")
    zone = relationship("Zone")


class MetricDirtyDay(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "metric_dirty_days"
    __table_args__ = (
        Index(
            "uq_metric_dirty_days_logical",
            "organization_id",
            "local_date",
            "timezone",
            unique=True,
        ),
        Index("ix_metric_dirty_days_due", "next_attempt_at", "locked_at"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    local_date: Mapped[date] = mapped_column(Date, nullable=False)
    timezone: Mapped[str] = mapped_column(String(64), nullable=False)
    next_attempt_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    locked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    locked_by: Mapped[str | None] = mapped_column(String(100))
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    attempt_count: Mapped[int] = mapped_column(
        Integer, default=0, server_default="0", nullable=False
    )
    last_error_code: Mapped[str | None] = mapped_column(String(100))
