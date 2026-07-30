from __future__ import annotations

import re
import uuid
from datetime import UTC, datetime
from typing import Literal

from pydantic import ConfigDict, Field, field_validator, model_validator

from app.api.schemas.common import StrictRequestModel
from app.api.schemas.v2_common import V2EffectivePermissions, V2Failure

RecordingMode = Literal["continuous", "motion", "event"]
RecordingSegmentStatus = Literal["available", "uploading", "missing", "expired", "deleted"]
ClipStatus = Literal["pending", "ready", "failed", "expired", "revoked"]
ClipExportStatus = Literal["queued", "running", "completed", "failed", "cancelled", "expired"]
ClipExportFailureCode = Literal[
    "edge_offline",
    "source_unavailable",
    "insufficient_recording",
    "export_failed",
]
TimelineAvailability = Literal["none", "partial", "complete", "unknown"]
TimelineGapReason = Literal[
    "not_recorded",
    "edge_offline",
    "missing_segment",
    "expired",
    "catalog_unavailable",
]
_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_IDEMPOTENCY_KEY = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:-]{7,127}$")
_EDGE_LOCATOR = re.compile(r"^[A-Za-z0-9_./:-]+$")


def _require_aware(value: datetime, *, field_name: str) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{field_name} must include a timezone")
    return value


class RecordingPolicyCreateRequest(StrictRequestModel):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "name": "Site default 30 days",
                    "site_id": "f26a8949-cbb4-4a12-97d0-eb36a5eb9c7c",
                    "recording_mode": "continuous",
                    "retention_days": 30,
                    "segment_duration_seconds": 10,
                    "record_audio": False,
                }
            ]
        }
    )

    name: str = Field(min_length=1, max_length=255)
    site_id: uuid.UUID | None = None
    camera_id: uuid.UUID | None = None
    recording_mode: RecordingMode = "continuous"
    retention_days: int = Field(ge=1, le=3650)
    segment_duration_seconds: int = Field(default=10, ge=2, le=600)
    record_audio: bool = False
    enabled: bool = True

    @model_validator(mode="after")
    def one_scope(self) -> RecordingPolicyCreateRequest:
        if self.site_id is not None and self.camera_id is not None:
            raise ValueError("recording policy may target a site or camera, not both")
        return self


class RecordingPolicyResponse(StrictRequestModel):
    model_config = ConfigDict(from_attributes=True, extra="forbid")

    id: uuid.UUID
    organization_id: uuid.UUID
    site_id: uuid.UUID | None
    camera_id: uuid.UUID | None
    created_by_user_id: uuid.UUID
    name: str
    recording_mode: RecordingMode
    retention_days: int
    segment_duration_seconds: int
    record_audio: bool
    enabled: bool
    created_at: datetime
    updated_at: datetime


class RecordingSegmentCatalogRequest(StrictRequestModel):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "edge_segment_id": "segment-20260729T120000Z-0001",
                    "camera_id": "4248ff0d-ac59-4630-a425-e7244b1db29f",
                    "started_at": "2026-07-29T12:00:00Z",
                    "ended_at": "2026-07-29T12:00:10Z",
                    "byte_size": 2048000,
                    "checksum_sha256": "a" * 64,
                    "expires_at": "2026-08-28T12:00:10Z",
                }
            ]
        }
    )

    edge_segment_id: str = Field(min_length=1, max_length=255)
    camera_id: uuid.UUID
    started_at: datetime
    ended_at: datetime
    byte_size: int = Field(ge=0)
    checksum_sha256: str | None = Field(default=None, min_length=64, max_length=64)
    status: RecordingSegmentStatus = "available"
    expires_at: datetime

    @model_validator(mode="after")
    def valid_time_range(self) -> RecordingSegmentCatalogRequest:
        if self.ended_at <= self.started_at:
            raise ValueError("ended_at must be after started_at")
        if self.expires_at <= self.ended_at:
            raise ValueError("expires_at must be after ended_at")
        return self

    @field_validator("checksum_sha256")
    @classmethod
    def valid_sha256(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.lower()
        if not _SHA256.fullmatch(normalized):
            raise ValueError("checksum_sha256 must be 64 hexadecimal characters")
        return normalized


class RecordingSegmentResponse(StrictRequestModel):
    model_config = ConfigDict(from_attributes=True, extra="forbid")

    id: uuid.UUID
    organization_id: uuid.UUID
    edge_device_id: uuid.UUID
    camera_id: uuid.UUID
    edge_segment_id: str
    started_at: datetime
    ended_at: datetime
    byte_size: int
    checksum_sha256: str | None
    storage_tier: str
    status: RecordingSegmentStatus
    expires_at: datetime
    created_at: datetime
    updated_at: datetime


class EdgeRecordingSegmentItem(StrictRequestModel):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "edge_segment_id": "3786acdf-833e-4a37-9f5a-ce1dfc1d193d",
                    "site_id": "f26a8949-cbb4-4a12-97d0-eb36a5eb9c7c",
                    "camera_id": "4248ff0d-ac59-4630-a425-e7244b1db29f",
                    "started_at": "2026-07-29T12:00:00Z",
                    "ended_at": "2026-07-29T12:00:10Z",
                    "duration_ms": 10000,
                    "codec": "h264",
                    "container": "mp4",
                    "width": 1920,
                    "height": 1080,
                    "byte_size": 2048000,
                    "checksum_sha256": "a" * 64,
                    "edge_locator": (
                        "4248ff0d-ac59-4630-a425-e7244b1db29f/"
                        "2026/07/29/3786acdf-833e-4a37-9f5a-ce1dfc1d193d.mp4"
                    ),
                    "status": "available",
                    "validation_state": "verified",
                    "expires_at": "2026-08-28T12:00:10Z",
                }
            ]
        }
    )

    edge_segment_id: str = Field(min_length=8, max_length=255, pattern=r"^[A-Za-z0-9_.:-]+$")
    site_id: uuid.UUID
    camera_id: uuid.UUID
    started_at: datetime
    ended_at: datetime
    duration_ms: int = Field(gt=0, le=600_000)
    codec: str = Field(min_length=1, max_length=50, pattern=r"^[A-Za-z0-9_.-]+$")
    container: str = Field(min_length=1, max_length=50, pattern=r"^[A-Za-z0-9_.-]+$")
    width: int = Field(gt=0, le=16384)
    height: int = Field(gt=0, le=16384)
    byte_size: int = Field(gt=0)
    checksum_sha256: str = Field(min_length=64, max_length=64)
    edge_locator: str = Field(min_length=8, max_length=255)
    status: Literal["available"] = "available"
    validation_state: Literal["verified"] = "verified"
    expires_at: datetime

    @field_validator("checksum_sha256")
    @classmethod
    def valid_required_sha256(cls, value: str) -> str:
        normalized = value.lower()
        if not _SHA256.fullmatch(normalized):
            raise ValueError("checksum_sha256 must be 64 hexadecimal characters")
        return normalized

    @field_validator("edge_locator")
    @classmethod
    def valid_edge_locator(cls, value: str) -> str:
        normalized = value.strip()
        if not _EDGE_LOCATOR.fullmatch(normalized):
            raise ValueError(
                "edge_locator may contain only letters, numbers, underscores, dots,"
                " dashes, colons, and forward slashes"
            )
        if normalized.startswith(("/", "\\")):
            raise ValueError("edge_locator must be a relative path")
        parts = normalized.split("/")
        if any(part in {"", ".", ".."} for part in parts):
            raise ValueError("edge_locator must not contain empty, dot, or dot-dot segments")
        return normalized

    @model_validator(mode="after")
    def validate_times_and_duration(self) -> EdgeRecordingSegmentItem:
        _require_aware(self.started_at, field_name="started_at")
        _require_aware(self.ended_at, field_name="ended_at")
        _require_aware(self.expires_at, field_name="expires_at")
        if self.ended_at <= self.started_at:
            raise ValueError("ended_at must be after started_at")
        if self.expires_at <= self.ended_at:
            raise ValueError("expires_at must be after ended_at")
        observed_ms = int((self.ended_at - self.started_at).total_seconds() * 1000)
        if abs(observed_ms - self.duration_ms) > max(1000, int(self.duration_ms * 0.1)):
            raise ValueError("duration_ms does not match the segment time range")
        return self


class EdgeRecordingSegmentBatchRequest(StrictRequestModel):
    segments: list[EdgeRecordingSegmentItem] = Field(min_length=1, max_length=100)


class EdgeRecordingSegmentResult(StrictRequestModel):
    edge_segment_id: str
    recording_segment_id: uuid.UUID
    status: Literal["accepted", "duplicate"]


class EdgeRecordingSegmentBatchResponse(StrictRequestModel):
    accepted_count: int = Field(ge=0)
    duplicate_count: int = Field(ge=0)
    results: list[EdgeRecordingSegmentResult]


class TimelineAvailabilityQuery(StrictRequestModel):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "camera_id": "4248ff0d-ac59-4630-a425-e7244b1db29f",
                    "from_time": "2026-07-29T06:00:00Z",
                    "to_time": "2026-07-29T12:00:00Z",
                    "include_gaps": True,
                    "max_intervals": 500,
                }
            ]
        }
    )

    camera_id: uuid.UUID
    from_time: datetime
    to_time: datetime
    include_gaps: bool = True
    max_intervals: int = Field(default=500, ge=1, le=2000)

    @model_validator(mode="after")
    def bounded_time_range(self) -> TimelineAvailabilityQuery:
        _require_aware(self.from_time, field_name="from_time")
        _require_aware(self.to_time, field_name="to_time")
        duration = (self.to_time - self.from_time).total_seconds()
        if duration <= 0:
            raise ValueError("to_time must be after from_time")
        if duration > 31 * 24 * 60 * 60:
            raise ValueError("timeline availability may cover at most 31 days")
        return self


class TimelineInterval(StrictRequestModel):
    started_at: datetime
    ended_at: datetime
    segment_count: int = Field(ge=1)
    byte_size: int = Field(ge=0)
    retention_expires_at: datetime | None = None

    @model_validator(mode="after")
    def valid_time_range(self) -> TimelineInterval:
        if self.ended_at <= self.started_at:
            raise ValueError("timeline interval ended_at must be after started_at")
        return self


class TimelineGap(StrictRequestModel):
    started_at: datetime
    ended_at: datetime
    reason: TimelineGapReason

    @model_validator(mode="after")
    def valid_time_range(self) -> TimelineGap:
        if self.ended_at <= self.started_at:
            raise ValueError("timeline gap ended_at must be after started_at")
        return self


class TimelineAvailabilityResponse(StrictRequestModel):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "organization_id": "79fb539e-6035-4d61-9278-67a0fd9fa3b2",
                    "site_id": "f26a8949-cbb4-4a12-97d0-eb36a5eb9c7c",
                    "edge_device_id": "ad983b50-0b82-4238-bad0-3f27a37baa0c",
                    "camera_id": "4248ff0d-ac59-4630-a425-e7244b1db29f",
                    "from_time": "2026-07-29T06:00:00Z",
                    "to_time": "2026-07-29T12:00:00Z",
                    "availability": "partial",
                    "intervals": [],
                    "gaps": [],
                    "generated_at": "2026-07-29T12:00:01Z",
                    "permissions": {
                        "role": "operator",
                        "can_view_live": True,
                        "can_view_recordings": True,
                        "can_export_clips": True,
                        "can_share_clips": False,
                        "can_search": True,
                        "can_manage_monitoring_agents": False,
                        "can_manage_incidents": True,
                        "can_view_runtime_telemetry": False,
                    },
                    "failure": None,
                }
            ]
        }
    )

    organization_id: uuid.UUID
    site_id: uuid.UUID
    edge_device_id: uuid.UUID
    camera_id: uuid.UUID
    from_time: datetime
    to_time: datetime
    availability: TimelineAvailability
    intervals: list[TimelineInterval] = Field(max_length=2000)
    gaps: list[TimelineGap] = Field(max_length=2000)
    generated_at: datetime
    permissions: V2EffectivePermissions
    failure: V2Failure | None = None


class ClipCreateRequest(StrictRequestModel):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "camera_id": "4248ff0d-ac59-4630-a425-e7244b1db29f",
                    "event_id": "5010f05d-a2ce-4d92-873f-96c1aaedfd55",
                    "title": "Gate entry evidence",
                    "started_at": "2026-07-29T12:00:00Z",
                    "ended_at": "2026-07-29T12:00:20Z",
                }
            ]
        }
    )

    camera_id: uuid.UUID
    event_id: uuid.UUID | None = None
    title: str | None = Field(default=None, min_length=1, max_length=255)
    started_at: datetime
    ended_at: datetime

    @model_validator(mode="after")
    def bounded_time_range(self) -> ClipCreateRequest:
        duration = (self.ended_at - self.started_at).total_seconds()
        if duration <= 0:
            raise ValueError("ended_at must be after started_at")
        if duration > 3600:
            raise ValueError("clip duration must not exceed one hour")
        return self


class ClipResponse(StrictRequestModel):
    model_config = ConfigDict(from_attributes=True, extra="forbid")

    id: uuid.UUID
    organization_id: uuid.UUID
    camera_id: uuid.UUID
    event_id: uuid.UUID | None
    requested_by_user_id: uuid.UUID
    title: str | None
    started_at: datetime
    ended_at: datetime
    status: ClipStatus
    content_type: str | None
    size_bytes: int | None
    checksum_sha256: str | None
    retention_expires_at: datetime | None
    revoked_at: datetime | None
    access_url: str | None = None
    access_expires_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class ClipExportJobCreateRequest(StrictRequestModel):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "camera_id": "4248ff0d-ac59-4630-a425-e7244b1db29f",
                    "idempotency_key": "export-20260729-north-gate-001",
                    "title": "North gate evidence",
                    "started_at": "2026-07-29T11:59:45Z",
                    "ended_at": "2026-07-29T12:00:15Z",
                }
            ]
        }
    )

    camera_id: uuid.UUID
    idempotency_key: str = Field(min_length=8, max_length=128)
    title: str | None = Field(default=None, min_length=1, max_length=255)
    started_at: datetime
    ended_at: datetime

    @field_validator("idempotency_key")
    @classmethod
    def safe_idempotency_key(cls, value: str) -> str:
        if not _IDEMPOTENCY_KEY.fullmatch(value):
            raise ValueError("idempotency_key contains unsupported characters")
        return value

    @model_validator(mode="after")
    def bounded_time_range(self) -> ClipExportJobCreateRequest:
        _require_aware(self.started_at, field_name="started_at")
        _require_aware(self.ended_at, field_name="ended_at")
        duration = (self.ended_at - self.started_at).total_seconds()
        if duration <= 0:
            raise ValueError("ended_at must be after started_at")
        if duration > 3600:
            raise ValueError("clip export duration must not exceed one hour")
        return self


class ClipExportJobResponse(StrictRequestModel):
    model_config = ConfigDict(from_attributes=True, extra="forbid")

    id: uuid.UUID
    organization_id: uuid.UUID
    site_id: uuid.UUID
    edge_device_id: uuid.UUID
    camera_id: uuid.UUID
    requested_by_user_id: uuid.UUID
    idempotency_key: str
    title: str | None
    started_at: datetime
    ended_at: datetime
    status: ClipExportStatus
    output_clip_id: uuid.UUID | None
    output_clip: ClipResponse | None
    failure_code: ClipExportFailureCode | None
    processing_started_at: datetime | None
    completed_at: datetime | None
    failed_at: datetime | None
    cancelled_at: datetime | None
    expires_at: datetime | None
    created_at: datetime
    updated_at: datetime

    @model_validator(mode="after")
    def valid_lifecycle(self) -> ClipExportJobResponse:
        if self.status == "completed" and (
            self.output_clip_id is None or self.output_clip is None or self.completed_at is None
        ):
            raise ValueError("completed clip export jobs require an output clip")
        if self.status == "failed" and (self.failure_code is None or self.failed_at is None):
            raise ValueError("failed clip export jobs require a failure code and timestamp")
        if self.status == "cancelled" and self.cancelled_at is None:
            raise ValueError("cancelled clip export jobs require a cancellation timestamp")
        return self


class ClipShareCreateRequest(StrictRequestModel):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "expires_at": "2026-07-30T12:00:00Z",
                    "max_views": 5,
                    "watermark_enabled": True,
                }
            ]
        }
    )

    expires_at: datetime
    max_views: int | None = Field(default=None, ge=1, le=10000)
    watermark_enabled: bool = True

    @field_validator("expires_at")
    @classmethod
    def future_expiry(cls, value: datetime) -> datetime:
        _require_aware(value, field_name="expires_at")
        if value <= datetime.now(UTC):
            raise ValueError("expires_at must be in the future")
        return value


class ClipShareResponse(StrictRequestModel):
    id: uuid.UUID
    organization_id: uuid.UUID
    clip_id: uuid.UUID
    created_by_user_id: uuid.UUID
    expires_at: datetime
    max_views: int | None
    view_count: int
    watermark_enabled: bool
    revoked_at: datetime | None
    access_url: str
    created_at: datetime
    updated_at: datetime


PlaybackJobStatus = Literal[
    "REQUESTED",
    "CLAIMED",
    "PREPARING",
    "UPLOADING",
    "READY",
    "FAILED",
    "EXPIRED",
    "CANCELLED",
]
ThumbnailStatus = Literal["REQUESTED", "CLAIMED", "READY", "FAILED", "EXPIRED"]
EvidenceArchiveStatus = Literal["VERIFYING", "AVAILABLE", "FAILED"]


class PlaybackJobCreateRequest(StrictRequestModel):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "camera_id": "4248ff0d-ac59-4630-a425-e7244b1db29f",
                    "idempotency_key": "playback-north-gate-20260730-001",
                    "started_at": "2026-07-30T06:00:00Z",
                    "ended_at": "2026-07-30T06:05:00Z",
                    "package_format": "mp4",
                }
            ]
        }
    )
    camera_id: uuid.UUID
    idempotency_key: str = Field(min_length=8, max_length=128)
    started_at: datetime
    ended_at: datetime
    package_format: Literal["mp4"] = "mp4"

    @field_validator("idempotency_key")
    @classmethod
    def safe_idempotency_key(cls, value: str) -> str:
        if not _IDEMPOTENCY_KEY.fullmatch(value):
            raise ValueError("idempotency_key contains unsupported characters")
        return value

    @model_validator(mode="after")
    def bounded_time_range(self) -> PlaybackJobCreateRequest:
        _require_aware(self.started_at, field_name="started_at")
        _require_aware(self.ended_at, field_name="ended_at")
        duration = (self.ended_at - self.started_at).total_seconds()
        if duration <= 0:
            raise ValueError("ended_at must be after started_at")
        if duration > 3600:
            raise ValueError("playback duration must not exceed one hour")
        return self


class PlaybackJobResponse(StrictRequestModel):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "id": "2af3dfd7-22ee-4872-91d4-2be40cf7e93d",
                    "organization_id": "79fb539e-6035-4d61-9278-67a0fd9fa3b2",
                    "site_id": "f26a8949-cbb4-4a12-97d0-eb36a5eb9c7c",
                    "edge_device_id": "ad983b50-0b82-4238-bad0-3f27a37baa0c",
                    "camera_id": "4248ff0d-ac59-4630-a425-e7244b1db29f",
                    "requested_by_user_id": "3b763469-b50b-45f0-9d9c-5397618f1235",
                    "started_at": "2026-07-30T06:00:00Z",
                    "ended_at": "2026-07-30T06:05:00Z",
                    "status": "READY",
                    "package_format": "mp4",
                    "playback_expires_at": "2026-07-30T06:20:00Z",
                    "failure_code": None,
                    "ready_at": "2026-07-30T06:01:30Z",
                    "access_url": "https://storage.example.invalid/signed/playback.mp4",
                    "access_expires_at": "2026-07-30T06:16:30Z",
                    "created_at": "2026-07-30T06:00:02Z",
                    "updated_at": "2026-07-30T06:01:30Z",
                }
            ]
        }
    )
    id: uuid.UUID
    organization_id: uuid.UUID
    site_id: uuid.UUID
    edge_device_id: uuid.UUID
    camera_id: uuid.UUID
    requested_by_user_id: uuid.UUID
    started_at: datetime
    ended_at: datetime
    status: PlaybackJobStatus
    package_format: Literal["mp4"]
    playback_expires_at: datetime
    failure_code: str | None
    ready_at: datetime | None
    access_url: str | None = None
    access_expires_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class EdgeMediaJobItem(StrictRequestModel):
    job_id: uuid.UUID
    job_type: Literal["playback", "thumbnail", "clip_export"]
    camera_id: uuid.UUID
    site_id: uuid.UUID
    started_at: datetime
    ended_at: datetime
    package_format: str
    source_segments: list[dict[str, object]] = Field(max_length=200)
    upload_url: str
    upload_headers: dict[str, str] = Field(default_factory=dict)
    storage_key: str
    content_type: str
    width: int | None = None
    height: int | None = None


class EdgeMediaJobBatchResponse(StrictRequestModel):
    jobs: list[EdgeMediaJobItem]


class EdgeJobStateRequest(StrictRequestModel):
    status: PlaybackJobStatus
    failure_code: str | None = Field(default=None, max_length=100)


class EdgeMediaJobCompleteRequest(StrictRequestModel):
    content_type: str = Field(min_length=1, max_length=120)
    size_bytes: int = Field(ge=0)
    checksum_sha256: str = Field(min_length=64, max_length=64)

    @field_validator("checksum_sha256")
    @classmethod
    def valid_sha256(cls, value: str) -> str:
        normalized = value.lower()
        if not _SHA256.fullmatch(normalized):
            raise ValueError("checksum_sha256 must be 64 hexadecimal characters")
        return normalized


class ThumbnailRequest(StrictRequestModel):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "camera_id": "4248ff0d-ac59-4630-a425-e7244b1db29f",
                    "from_time": "2026-07-30T06:00:00Z",
                    "to_time": "2026-07-30T07:00:00Z",
                    "interval_seconds": 300,
                    "width": 320,
                    "height": 180,
                }
            ]
        }
    )
    camera_id: uuid.UUID
    from_time: datetime
    to_time: datetime
    interval_seconds: int = Field(default=60, ge=10, le=3600)
    width: int = Field(default=320, ge=64, le=640)
    height: int = Field(default=180, ge=64, le=480)

    @model_validator(mode="after")
    def bounded_range(self) -> ThumbnailRequest:
        _require_aware(self.from_time, field_name="from_time")
        _require_aware(self.to_time, field_name="to_time")
        duration = (self.to_time - self.from_time).total_seconds()
        if duration <= 0:
            raise ValueError("to_time must be after from_time")
        if duration > 24 * 60 * 60:
            raise ValueError("thumbnail requests may cover at most 24 hours")
        if int(duration / self.interval_seconds) > 200:
            raise ValueError("thumbnail request would exceed the maximum thumbnail count")
        return self


class ThumbnailResponse(StrictRequestModel):
    id: uuid.UUID
    camera_id: uuid.UUID
    capture_timestamp: datetime
    status: ThumbnailStatus
    width: int
    height: int
    access_url: str | None = None
    access_expires_at: datetime | None = None
    failure_code: str | None = None


class EvidenceArchiveCreateRequest(StrictRequestModel):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "clip_id": "48753e34-042b-4fc2-b37f-c12cd095e00b",
                    "related_event_id": "5010f05d-a2ce-4d92-873f-96c1aaedfd55",
                    "related_incident_id": None,
                }
            ]
        }
    )
    clip_id: uuid.UUID
    related_event_id: uuid.UUID | None = None
    related_incident_id: uuid.UUID | None = None


class EvidenceArchiveResponse(StrictRequestModel):
    id: uuid.UUID
    organization_id: uuid.UUID
    site_id: uuid.UUID
    camera_id: uuid.UUID
    clip_id: uuid.UUID
    created_by_user_id: uuid.UUID
    related_event_id: uuid.UUID | None
    related_incident_id: uuid.UUID | None
    requested_started_at: datetime
    requested_ended_at: datetime
    actual_started_at: datetime
    actual_ended_at: datetime
    checksum_sha256: str | None
    byte_size: int
    media_format: str
    codec: str | None
    status: EvidenceArchiveStatus
    protection_status: str
    failure_code: str | None
    created_at: datetime
    updated_at: datetime
