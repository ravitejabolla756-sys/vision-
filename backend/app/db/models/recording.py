from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy import Uuid as SQLUuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.db.mixins import TimestampMixin, UUIDPrimaryKeyMixin


class RecordingPolicy(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "recording_policies"
    __table_args__ = (
        CheckConstraint(
            "(site_id IS NULL AND camera_id IS NULL) OR "
            "(site_id IS NOT NULL AND camera_id IS NULL) OR "
            "(site_id IS NULL AND camera_id IS NOT NULL)",
            name="recording_policy_single_scope",
        ),
        CheckConstraint("retention_days > 0", name="recording_policy_retention_positive"),
        CheckConstraint(
            "segment_duration_seconds BETWEEN 2 AND 600",
            name="recording_policy_segment_duration",
        ),
        CheckConstraint(
            "recording_mode IN ('continuous', 'motion', 'event')",
            name="recording_policy_mode",
        ),
        Index("ix_recording_policies_organization_enabled", "organization_id", "enabled"),
        Index("ix_recording_policies_site", "site_id"),
        Index("ix_recording_policies_camera", "camera_id"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    site_id: Mapped[uuid.UUID | None] = mapped_column(
        SQLUuid, ForeignKey("sites.id", ondelete="CASCADE")
    )
    camera_id: Mapped[uuid.UUID | None] = mapped_column(
        SQLUuid, ForeignKey("cameras.id", ondelete="CASCADE")
    )
    created_by_user_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    recording_mode: Mapped[str] = mapped_column(
        String(32), default="continuous", server_default="continuous", nullable=False
    )
    retention_days: Mapped[int] = mapped_column(Integer, nullable=False)
    segment_duration_seconds: Mapped[int] = mapped_column(
        Integer, default=10, server_default="10", nullable=False
    )
    record_audio: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default="0", nullable=False
    )
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, server_default="1", nullable=False)

    organization = relationship("Organization")
    site = relationship("Site")
    camera = relationship("Camera")
    created_by_user = relationship("User")


class RecordingSegment(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "recording_segments"
    __table_args__ = (
        UniqueConstraint(
            "organization_id",
            "camera_id",
            "edge_segment_id",
            name="uq_recording_segments_edge_segment",
        ),
        CheckConstraint("ended_at > started_at", name="recording_segment_time_range"),
        CheckConstraint("byte_size >= 0", name="recording_segment_byte_size"),
        CheckConstraint(
            "duration_ms IS NULL OR duration_ms > 0",
            name="recording_segment_duration",
        ),
        CheckConstraint(
            "(width IS NULL AND height IS NULL) OR (width > 0 AND height > 0)",
            name="recording_segment_resolution",
        ),
        CheckConstraint(
            "checksum_sha256 IS NULL OR length(checksum_sha256) = 64",
            name="recording_segment_checksum",
        ),
        UniqueConstraint(
            "organization_id",
            "edge_device_id",
            "edge_locator",
            name="uq_recording_segments_edge_locator",
        ),
        CheckConstraint(
            "status IN ('available', 'uploading', 'missing', 'expired', 'deleted')",
            name="recording_segment_status",
        ),
        Index(
            "ix_recording_segments_camera_started",
            "organization_id",
            "camera_id",
            "started_at",
        ),
        Index("ix_recording_segments_expiry", "expires_at"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    site_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("sites.id", ondelete="CASCADE"), nullable=False
    )
    edge_device_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("edge_devices.id", ondelete="CASCADE"), nullable=False
    )
    camera_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("cameras.id", ondelete="CASCADE"), nullable=False
    )
    edge_segment_id: Mapped[str] = mapped_column(String(255), nullable=False)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    ended_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    duration_ms: Mapped[int | None] = mapped_column(Integer)
    codec: Mapped[str | None] = mapped_column(String(50))
    container: Mapped[str | None] = mapped_column(String(50))
    width: Mapped[int | None] = mapped_column(Integer)
    height: Mapped[int | None] = mapped_column(Integer)
    byte_size: Mapped[int] = mapped_column(BigInteger, nullable=False)
    edge_locator: Mapped[str | None] = mapped_column(String(255))
    checksum_sha256: Mapped[str | None] = mapped_column(String(64))
    storage_tier: Mapped[str] = mapped_column(
        String(32), default="edge_local", server_default="edge_local", nullable=False
    )
    status: Mapped[str] = mapped_column(
        String(32), default="available", server_default="available", nullable=False
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    organization = relationship("Organization")
    site = relationship("Site")
    edge_device = relationship("EdgeDevice")
    camera = relationship("Camera")


class RecordingGap(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "recording_gaps"
    __table_args__ = (
        CheckConstraint(
            "ended_at IS NULL OR ended_at > started_at", name="recording_gap_time_range"
        ),
        CheckConstraint(
            "reason IN ('not_recorded', 'edge_offline', 'missing_segment', 'expired', "
            "'catalog_unavailable', 'camera_disconnected', 'recorder_crash', 'manual_stop', "
            "'corrupt_segment', 'storage_reserve', 'unknown')",
            name="recording_gap_reason",
        ),
        CheckConstraint(
            "recovery_status IN ('open', 'recovered', 'unrecoverable')",
            name="recording_gap_recovery_status",
        ),
        Index("ix_recording_gaps_camera_started", "organization_id", "camera_id", "started_at"),
        Index("ix_recording_gaps_site_started", "organization_id", "site_id", "started_at"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    site_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("sites.id", ondelete="CASCADE"), nullable=False
    )
    edge_device_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("edge_devices.id", ondelete="CASCADE"), nullable=False
    )
    camera_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("cameras.id", ondelete="CASCADE"), nullable=False
    )
    edge_gap_id: Mapped[str | None] = mapped_column(String(255))
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    reason: Mapped[str] = mapped_column(String(64), nullable=False)
    recovery_status: Mapped[str] = mapped_column(
        String(32), default="open", server_default="open", nullable=False
    )
    source: Mapped[str] = mapped_column(
        String(32), default="cloud_catalog", server_default="cloud_catalog", nullable=False
    )

    organization = relationship("Organization")
    site = relationship("Site")
    edge_device = relationship("EdgeDevice")
    camera = relationship("Camera")


class RecordingPlaybackJob(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "recording_playback_jobs"
    __table_args__ = (
        UniqueConstraint(
            "organization_id",
            "idempotency_key",
            name="uq_recording_playback_jobs_organization_idempotency",
        ),
        CheckConstraint("ended_at > started_at", name="recording_playback_job_time_range"),
        CheckConstraint(
            "status IN ('REQUESTED', 'CLAIMED', 'PREPARING', 'UPLOADING', 'READY', "
            "'FAILED', 'EXPIRED', 'CANCELLED')",
            name="recording_playback_job_status",
        ),
        CheckConstraint(
            "asset_size_bytes IS NULL OR asset_size_bytes >= 0", name="playback_asset_size"
        ),
        CheckConstraint(
            "asset_sha256 IS NULL OR length(asset_sha256) = 64",
            name="playback_asset_checksum",
        ),
        Index("ix_recording_playback_jobs_edge_status", "edge_device_id", "status", "created_at"),
        Index("ix_recording_playback_jobs_organization_created", "organization_id", "created_at"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    site_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("sites.id", ondelete="CASCADE"), nullable=False
    )
    edge_device_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("edge_devices.id", ondelete="CASCADE"), nullable=False
    )
    camera_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("cameras.id", ondelete="CASCADE"), nullable=False
    )
    requested_by_user_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    idempotency_key: Mapped[str] = mapped_column(String(128), nullable=False)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    ended_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    status: Mapped[str] = mapped_column(
        String(32), default="REQUESTED", server_default="REQUESTED", nullable=False
    )
    package_format: Mapped[str] = mapped_column(
        String(32), default="mp4", server_default="mp4", nullable=False
    )
    asset_storage_key: Mapped[str | None] = mapped_column(String(512))
    asset_content_type: Mapped[str | None] = mapped_column(String(120))
    asset_size_bytes: Mapped[int | None] = mapped_column(BigInteger)
    asset_sha256: Mapped[str | None] = mapped_column(String(64))
    playback_expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    claimed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ready_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    failed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    failure_code: Mapped[str | None] = mapped_column(String(100))
    source_segment_ids: Mapped[str | None] = mapped_column(String(2048))

    organization = relationship("Organization")
    site = relationship("Site")
    edge_device = relationship("EdgeDevice")
    camera = relationship("Camera")
    requested_by_user = relationship("User")


class RecordingThumbnail(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "recording_thumbnails"
    __table_args__ = (
        UniqueConstraint(
            "organization_id",
            "camera_id",
            "bucket_started_at",
            name="uq_recording_thumbnails_camera_bucket",
        ),
        CheckConstraint("width > 0 AND height > 0", name="recording_thumbnail_dimensions"),
        CheckConstraint("byte_size >= 0", name="recording_thumbnail_byte_size"),
        CheckConstraint(
            "checksum_sha256 IS NULL OR length(checksum_sha256) = 64",
            name="recording_thumbnail_checksum",
        ),
        CheckConstraint(
            "status IN ('REQUESTED', 'CLAIMED', 'READY', 'FAILED', 'EXPIRED')",
            name="recording_thumbnail_status",
        ),
        Index(
            "ix_recording_thumbnails_camera_bucket",
            "organization_id",
            "camera_id",
            "bucket_started_at",
        ),
        Index("ix_recording_thumbnails_edge_status", "edge_device_id", "status"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    site_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("sites.id", ondelete="CASCADE"), nullable=False
    )
    edge_device_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("edge_devices.id", ondelete="CASCADE"), nullable=False
    )
    camera_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("cameras.id", ondelete="CASCADE"), nullable=False
    )
    source_segment_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("recording_segments.id", ondelete="CASCADE"), nullable=False
    )
    requested_by_user_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    bucket_started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    capture_timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    status: Mapped[str] = mapped_column(
        String(32), default="REQUESTED", server_default="REQUESTED", nullable=False
    )
    storage_key: Mapped[str | None] = mapped_column(String(512))
    content_type: Mapped[str | None] = mapped_column(String(120))
    width: Mapped[int] = mapped_column(Integer, nullable=False)
    height: Mapped[int] = mapped_column(Integer, nullable=False)
    byte_size: Mapped[int] = mapped_column(
        BigInteger, default=0, server_default="0", nullable=False
    )
    checksum_sha256: Mapped[str | None] = mapped_column(String(64))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    failed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    failure_code: Mapped[str | None] = mapped_column(String(100))

    organization = relationship("Organization")
    site = relationship("Site")
    edge_device = relationship("EdgeDevice")
    camera = relationship("Camera")
    source_segment = relationship("RecordingSegment")
    requested_by_user = relationship("User")


class Clip(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "clips"
    __table_args__ = (
        CheckConstraint("ended_at > started_at", name="clip_time_range"),
        CheckConstraint("size_bytes IS NULL OR size_bytes >= 0", name="clip_size"),
        CheckConstraint(
            "status IN ('pending', 'ready', 'failed', 'expired', 'revoked')",
            name="clip_status",
        ),
        Index("ix_clips_organization_created", "organization_id", "created_at"),
        Index("ix_clips_camera_started", "camera_id", "started_at"),
        Index("ix_clips_event", "event_id"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    camera_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("cameras.id", ondelete="CASCADE"), nullable=False
    )
    event_id: Mapped[uuid.UUID | None] = mapped_column(
        SQLUuid, ForeignKey("events.id", ondelete="SET NULL")
    )
    requested_by_user_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    title: Mapped[str | None] = mapped_column(String(255))
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    ended_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    status: Mapped[str] = mapped_column(
        String(32), default="pending", server_default="pending", nullable=False
    )
    storage_key: Mapped[str | None] = mapped_column(String(512))
    content_type: Mapped[str | None] = mapped_column(String(120))
    size_bytes: Mapped[int | None] = mapped_column(BigInteger)
    checksum_sha256: Mapped[str | None] = mapped_column(String(64))
    retention_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    organization = relationship("Organization")
    camera = relationship("Camera")
    event = relationship("Event")
    requested_by_user = relationship("User")
    share_links = relationship("ClipShareLink", back_populates="clip", cascade="all, delete-orphan")


class ClipShareLink(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "clip_share_links"
    __table_args__ = (
        UniqueConstraint("token_digest", name="uq_clip_share_links_token_digest"),
        CheckConstraint("max_views IS NULL OR max_views > 0", name="clip_share_link_max_views"),
        CheckConstraint("view_count >= 0", name="clip_share_link_view_count"),
        CheckConstraint("expires_at > created_at", name="clip_share_link_future_expiry"),
        Index("ix_clip_share_links_organization_expiry", "organization_id", "expires_at"),
        Index("ix_clip_share_links_clip", "clip_id"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    clip_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("clips.id", ondelete="CASCADE"), nullable=False
    )
    created_by_user_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    token_digest: Mapped[str] = mapped_column(String(64), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    max_views: Mapped[int | None] = mapped_column(Integer)
    view_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    watermark_enabled: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default="1", nullable=False
    )
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    organization = relationship("Organization")
    clip = relationship("Clip", back_populates="share_links")
    created_by_user = relationship("User")


class ClipExportJob(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "clip_export_jobs"
    __table_args__ = (
        UniqueConstraint(
            "organization_id",
            "idempotency_key",
            name="uq_clip_export_jobs_organization_idempotency",
        ),
        CheckConstraint("ended_at > started_at", name="clip_export_job_time_range"),
        CheckConstraint(
            "status IN ('queued', 'running', 'completed', 'failed', 'cancelled', 'expired')",
            name="clip_export_job_status",
        ),
        CheckConstraint(
            "failure_code IS NULL OR failure_code IN "
            "('edge_offline', 'source_unavailable', 'insufficient_recording', 'export_failed')",
            name="clip_export_job_failure_code",
        ),
        CheckConstraint(
            "(status = 'completed' AND output_clip_id IS NOT NULL AND completed_at IS NOT NULL) "
            "OR (status != 'completed' AND output_clip_id IS NULL)",
            name="clip_export_job_completed_output",
        ),
        CheckConstraint(
            "(status = 'failed' AND failure_code IS NOT NULL AND failed_at IS NOT NULL) "
            "OR (status != 'failed' AND failure_code IS NULL AND failed_at IS NULL)",
            name="clip_export_job_failure_state",
        ),
        CheckConstraint(
            "(status = 'cancelled' AND cancelled_at IS NOT NULL) "
            "OR (status != 'cancelled' AND cancelled_at IS NULL)",
            name="clip_export_job_cancelled_state",
        ),
        CheckConstraint(
            "expires_at IS NULL OR expires_at > created_at",
            name="clip_export_job_future_expiry",
        ),
        Index(
            "ix_clip_export_jobs_organization_status_created",
            "organization_id",
            "status",
            "created_at",
        ),
        Index("ix_clip_export_jobs_camera_created", "camera_id", "created_at"),
        Index("ix_clip_export_jobs_edge_status", "edge_device_id", "status"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    site_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("sites.id", ondelete="CASCADE"), nullable=False
    )
    edge_device_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("edge_devices.id", ondelete="CASCADE"), nullable=False
    )
    camera_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("cameras.id", ondelete="CASCADE"), nullable=False
    )
    requested_by_user_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    idempotency_key: Mapped[str] = mapped_column(String(128), nullable=False)
    title: Mapped[str | None] = mapped_column(String(255))
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    ended_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    status: Mapped[str] = mapped_column(
        String(32), default="queued", server_default="queued", nullable=False
    )
    output_clip_id: Mapped[uuid.UUID | None] = mapped_column(
        SQLUuid, ForeignKey("clips.id", ondelete="RESTRICT")
    )
    failure_code: Mapped[str | None] = mapped_column(String(100))
    processing_started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    failed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    organization = relationship("Organization")
    site = relationship("Site")
    edge_device = relationship("EdgeDevice")
    camera = relationship("Camera")
    requested_by_user = relationship("User")
    output_clip = relationship("Clip")


class EvidenceArchive(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "evidence_archives"
    __table_args__ = (
        UniqueConstraint("organization_id", "clip_id", name="uq_evidence_archives_clip"),
        CheckConstraint(
            "status IN ('VERIFYING', 'AVAILABLE', 'FAILED')",
            name="evidence_archive_status",
        ),
        CheckConstraint(
            "checksum_sha256 IS NULL OR length(checksum_sha256) = 64",
            name="evidence_archive_checksum",
        ),
        CheckConstraint("byte_size >= 0", name="evidence_archive_byte_size"),
        Index("ix_evidence_archives_organization_created", "organization_id", "created_at"),
        Index("ix_evidence_archives_camera_created", "camera_id", "created_at"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    site_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("sites.id", ondelete="CASCADE"), nullable=False
    )
    camera_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("cameras.id", ondelete="CASCADE"), nullable=False
    )
    clip_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("clips.id", ondelete="RESTRICT"), nullable=False
    )
    created_by_user_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    related_event_id: Mapped[uuid.UUID | None] = mapped_column(
        SQLUuid, ForeignKey("events.id", ondelete="SET NULL")
    )
    related_incident_id: Mapped[uuid.UUID | None] = mapped_column(
        SQLUuid, ForeignKey("incidents.id", ondelete="SET NULL")
    )
    requested_started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    requested_ended_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    actual_started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    actual_ended_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    source_segment_ids: Mapped[str] = mapped_column(String(2048), nullable=False)
    storage_key: Mapped[str] = mapped_column(String(512), nullable=False)
    checksum_sha256: Mapped[str | None] = mapped_column(String(64))
    byte_size: Mapped[int] = mapped_column(BigInteger, nullable=False)
    media_format: Mapped[str] = mapped_column(String(32), nullable=False)
    codec: Mapped[str | None] = mapped_column(String(50))
    status: Mapped[str] = mapped_column(
        String(32), default="VERIFYING", server_default="VERIFYING", nullable=False
    )
    protection_status: Mapped[str] = mapped_column(
        String(32), default="evidence_linked", server_default="evidence_linked", nullable=False
    )
    failure_code: Mapped[str | None] = mapped_column(String(100))

    organization = relationship("Organization")
    site = relationship("Site")
    camera = relationship("Camera")
    clip = relationship("Clip")
    created_by_user = relationship("User")
