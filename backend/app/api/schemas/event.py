from __future__ import annotations

import math
import uuid
from datetime import datetime
from typing import Literal

from pydantic import ConfigDict, Field, field_validator, model_validator

from app.api.schemas.common import StrictRequestModel

SupportedEventType = Literal[
    "person",
    "intrusion",
    "crowd",
    "boundary_crossing",
    "loitering",
    "fall",
    "fire",
    "smoke",
    "fight",
    "vehicle_count",
    "vehicle_count_threshold",
    "wrong_direction_candidate",
    "stopped_vehicle_candidate",
    "parking_occupancy",
    "congestion_candidate",
    "restricted_vehicle_candidate",
]
LifecycleStatus = Literal["new", "acknowledged", "resolved", "false_positive"]
MediaKind = Literal["snapshot", "clip"]
UploadStatus = Literal["pending", "uploaded", "failed", "expired"]

SUPPORTED_EVENT_TYPES = {
    "person",
    "intrusion",
    "crowd",
    "boundary_crossing",
    "loitering",
    "fall",
    "fire",
    "smoke",
    "fight",
    "vehicle_count",
    "vehicle_count_threshold",
    "wrong_direction_candidate",
    "stopped_vehicle_candidate",
    "parking_occupancy",
    "congestion_candidate",
    "restricted_vehicle_candidate",
}
SNAPSHOT_CONTENT_TYPES = {"image/jpeg", "image/png", "image/webp"}
CLIP_CONTENT_TYPES = {"video/mp4"}
FORBIDDEN_METADATA_KEYS = {
    "name",
    "student_name",
    "student_id",
    "person_name",
    "person_id",
    "employee_name",
    "employee_id",
    "visitor_name",
    "visitor_id",
    "driver_name",
    "driver_id",
    "face",
    "face_embedding",
    "facial_embedding",
    "identity",
    "authorization",
    "token",
    "credential",
    "password",
    "rtsp_url",
    "url",
}


class DetectionBox(StrictRequestModel):
    x: float = Field(ge=0, le=1)
    y: float = Field(ge=0, le=1)
    width: float = Field(gt=0, le=1)
    height: float = Field(gt=0, le=1)
    confidence: float | None = Field(default=None, ge=0, le=1)

    @model_validator(mode="after")
    def validate_bounds(self) -> DetectionBox:
        if self.x + self.width > 1 or self.y + self.height > 1:
            raise ValueError("bounding box must remain within normalized frame bounds")
        return self


class EventMetadata(StrictRequestModel):
    simulated: bool = False
    source: Literal["edge_simulator", "edge_detector", "approved_demo_video"] = "edge_detector"
    detection_pack: str | None = Field(default=None, max_length=80)
    approved_demo_asset_id: str | None = Field(
        default=None,
        max_length=120,
        pattern=r"^[A-Za-z0-9_.-]+$",
    )
    detection_boxes: list[DetectionBox] = Field(default_factory=list, max_length=20)
    notes: str | None = Field(default=None, max_length=500)
    vehicle_class: Literal["bicycle", "motorcycle", "car", "bus", "truck"] | None = None
    vehicle_count: int | None = Field(default=None, ge=0, le=100000)
    vehicle_counts: dict[str, int] | None = None
    direction: str | None = Field(default=None, max_length=40)
    line_id: str | None = Field(default=None, max_length=120)
    model_id: uuid.UUID | None = None
    model_assignment_id: uuid.UUID | None = None
    model_version: str | None = Field(default=None, max_length=120)
    zone_kind: str | None = Field(default=None, max_length=80)
    bucket_start: datetime | None = None
    duration_seconds: float | None = Field(default=None, ge=0.0, le=86400.0)

    @model_validator(mode="before")
    @classmethod
    def reject_sensitive_metadata(cls, value: object) -> object:
        if isinstance(value, dict):
            unsafe = {key for key in value if key.lower() in FORBIDDEN_METADATA_KEYS}
            if unsafe:
                raise ValueError("event metadata cannot contain identities or credentials")
        return value

    @field_validator("vehicle_counts")
    @classmethod
    def validate_vehicle_counts(cls, value: dict[str, int] | None) -> dict[str, int] | None:
        if value is None:
            return None
        allowed = {"bicycle", "motorcycle", "car", "bus", "truck"}
        if any(key not in allowed for key in value):
            raise ValueError("vehicle_counts contains unsupported vehicle class")
        if any(count < 0 or count > 100000 for count in value.values()):
            raise ValueError("vehicle_counts must be bounded non-negative counts")
        return value


class EdgeEventIngestRequest(StrictRequestModel):
    edge_event_id: str = Field(min_length=1, max_length=255)
    camera_id: uuid.UUID
    zone_id: uuid.UUID | None = None
    event_type: SupportedEventType
    confidence: float = Field(ge=0, le=1)
    occurred_at: datetime
    edge_detected_at: datetime | None = None
    person_count: int | None = Field(default=None, ge=0, le=10000)
    metadata: EventMetadata = Field(default_factory=EventMetadata)

    @model_validator(mode="before")
    @classmethod
    def reject_unsafe_fields(cls, value: object) -> object:
        if isinstance(value, dict):
            forbidden = {"organization_id", "edge_device_id", "media", "snapshot", "clip", "base64"}
            if forbidden.intersection(value):
                raise ValueError("unsafe event fields are not accepted")
        return value

    @field_validator("confidence")
    @classmethod
    def reject_non_finite_confidence(cls, value: float) -> float:
        if not math.isfinite(value):
            raise ValueError("confidence must be finite")
        return value


class EventActionRequest(StrictRequestModel):
    reason_code: str | None = Field(default=None, max_length=100)
    note: str | None = Field(default=None, max_length=500)


class FalsePositiveRequest(EventActionRequest):
    reason_code: str = Field(min_length=1, max_length=100)


class EventMediaUploadCreateRequest(StrictRequestModel):
    media_type: MediaKind
    content_type: str = Field(max_length=120)
    expected_size_bytes: int = Field(gt=0)


class EventMediaUploadCreateResponse(StrictRequestModel):
    id: uuid.UUID
    media_type: MediaKind
    content_type: str
    expected_size_bytes: int
    upload_url: str
    upload_expires_at: datetime


class EventMediaCompleteRequest(StrictRequestModel):
    checksum: str | None = Field(default=None, max_length=128)


class EventMediaResponse(StrictRequestModel):
    id: uuid.UUID
    event_id: uuid.UUID
    media_type: MediaKind
    content_type: str
    expected_size_bytes: int
    actual_size_bytes: int | None
    checksum: str | None
    upload_status: UploadStatus
    uploaded_at: datetime | None
    retention_expires_at: datetime
    created_at: datetime


class EventActionResponse(StrictRequestModel):
    id: uuid.UUID
    event_id: uuid.UUID
    user_id: uuid.UUID
    action: Literal["acknowledged", "resolved", "marked_false_positive"]
    reason_code: str | None
    note: str | None
    created_at: datetime


class EventResponse(StrictRequestModel):
    model_config = ConfigDict(from_attributes=True, extra="forbid")

    id: uuid.UUID
    organization_id: uuid.UUID
    edge_device_id: uuid.UUID
    camera_id: uuid.UUID
    zone_id: uuid.UUID | None
    edge_event_id: str
    data_origin: Literal["live", "demo", "test"]
    demo_session_id: uuid.UUID | None
    event_type: SupportedEventType
    confidence: float
    status: LifecycleStatus
    occurred_at: datetime
    edge_detected_at: datetime | None
    cloud_received_at: datetime
    person_count: int | None
    metadata: EventMetadata
    media: list[EventMediaResponse]
    actions: list[EventActionResponse]
    created_at: datetime
    updated_at: datetime


class EdgeEventIngestResponse(StrictRequestModel):
    event: EventResponse
    ingestion_status: Literal["created", "duplicate"]


class MediaAccessResponse(StrictRequestModel):
    media_id: uuid.UUID
    access_url: str
    expires_at: datetime


class RetentionCleanupResult(StrictRequestModel):
    dry_run: bool
    expired_count: int
    deleted_count: int
    missing_count: int
