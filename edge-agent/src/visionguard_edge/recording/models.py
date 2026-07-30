from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from pathlib import Path


class SegmentState(StrEnum):
    WRITING = "WRITING"
    FINALIZED = "FINALIZED"
    AVAILABLE = "AVAILABLE"
    CORRUPT = "CORRUPT"
    QUARANTINED = "QUARANTINED"
    PENDING_DELETE = "PENDING_DELETE"
    DELETED = "DELETED"
    FAILED = "FAILED"


class ValidationState(StrEnum):
    PENDING = "PENDING"
    VERIFIED = "VERIFIED"
    FAILED = "FAILED"


class SyncState(StrEnum):
    PENDING = "PENDING"
    SYNCED = "SYNCED"
    FAILED = "FAILED"
    NOT_APPLICABLE = "NOT_APPLICABLE"


class GapReason(StrEnum):
    STREAM_UNAVAILABLE = "STREAM_UNAVAILABLE"
    CAMERA_DISCONNECTED = "CAMERA_DISCONNECTED"
    EDGE_RESTART = "EDGE_RESTART"
    RECORDER_CRASH = "RECORDER_CRASH"
    STORAGE_RESERVE = "STORAGE_RESERVE"
    OUT_OF_SPACE = "OUT_OF_SPACE"
    CLOCK_DISCONTINUITY = "CLOCK_DISCONTINUITY"
    CORRUPT_SEGMENT = "CORRUPT_SEGMENT"
    MANUAL_STOP = "MANUAL_STOP"
    CONFIGURATION_CHANGE = "CONFIGURATION_CHANGE"
    UNKNOWN = "UNKNOWN"


class RecoveryState(StrEnum):
    OPEN = "OPEN"
    RECOVERED = "RECOVERED"
    UNRECOVERABLE = "UNRECOVERABLE"


@dataclass(frozen=True, slots=True)
class RecordingConfig:
    root: Path
    catalogue_path: Path
    storage_reserve_bytes: int
    max_cameras: int
    retry_base_seconds: float
    retry_max_seconds: float
    shutdown_timeout_seconds: float
    retention_batch_size: int = 100


@dataclass(frozen=True, slots=True)
class CameraRecordingSpec:
    organization_id: uuid.UUID
    site_id: uuid.UUID
    edge_device_id: uuid.UUID
    camera_id: uuid.UUID
    segment_duration_seconds: int
    retention_days: int
    record_audio: bool = False


@dataclass(frozen=True, slots=True)
class SegmentProbe:
    duration_seconds: float
    codec: str
    container: str
    width: int
    height: int


@dataclass(frozen=True, slots=True)
class SegmentRecord:
    segment_id: str
    organization_id: str
    site_id: str
    edge_device_id: str
    camera_id: str
    started_at: datetime
    ended_at: datetime
    duration_ms: int
    codec: str | None
    container: str | None
    width: int | None
    height: int | None
    byte_size: int
    checksum_sha256: str | None
    relative_locator: str
    state: SegmentState
    validation_state: ValidationState
    sync_state: SyncState
    retention_expires_at: datetime
    protected: bool
    evidence_linked: bool
    legal_hold: bool
    failure_reason: str | None
    created_at: datetime
    finalized_at: datetime | None
    deleted_at: datetime | None
    sync_attempts: int

    def cloud_payload(self) -> dict[str, object]:
        if self.state is not SegmentState.AVAILABLE:
            raise ValueError("Only available segments can be submitted.")
        if self.validation_state is not ValidationState.VERIFIED:
            raise ValueError("Only verified segments can be submitted.")
        if None in (self.codec, self.container, self.width, self.height, self.checksum_sha256):
            raise ValueError("Verified segment metadata is incomplete.")
        return {
            "edge_segment_id": self.segment_id,
            "site_id": self.site_id,
            "camera_id": self.camera_id,
            "started_at": self.started_at.isoformat(),
            "ended_at": self.ended_at.isoformat(),
            "duration_ms": self.duration_ms,
            "codec": self.codec,
            "container": self.container,
            "width": self.width,
            "height": self.height,
            "byte_size": self.byte_size,
            "checksum_sha256": self.checksum_sha256,
            "edge_locator": self.relative_locator,
            "status": "available",
            "validation_state": "verified",
            "expires_at": self.retention_expires_at.isoformat(),
        }


@dataclass(frozen=True, slots=True)
class RetentionDecision:
    segment_id: str
    relative_locator: str
    byte_size: int
    reason: str
