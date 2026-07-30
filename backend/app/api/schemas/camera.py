from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import ConfigDict, Field, field_validator, model_validator

from app.api.schemas.common import StrictRequestModel
from app.api.schemas.model_registry import EdgeModelAssignment
from app.db.validators import validate_normalized_polygon

CameraHealthStatus = Literal["pending", "online", "degraded", "offline", "error", "disabled"]
ZoneKind = Literal[
    "restricted",
    "crowd",
    "entry_exit",
    "road_lane",
    "entry_gate",
    "exit_gate",
    "parking_zone",
    "no_stop",
    "restricted_vehicle",
    "generic",
]
CountingTarget = Literal["people", "vehicles"]
CountingDirection = Literal["entry", "exit", "forward", "reverse"]
ObjectClass = Literal[
    "person",
    "car",
    "bus",
    "van",
    "truck",
    "motorcycle",
    "bicycle",
]
ObjectCountingMode = Literal["frame_entry", "line_crossing", "zone_entry"]

FORBIDDEN_CAMERA_FIELD_NAMES = {
    "organization_id",
    "rtsp_url",
    "rtsp",
    "url",
    "username",
    "password",
    "credential",
    "credentials",
    "connection_string",
    "connection_url",
    "onvif_username",
    "onvif_password",
    "encrypted_connection_config",
}


def _default_object_counting_modes() -> list[ObjectCountingMode]:
    return ["line_crossing"]


def _default_object_classes() -> list[ObjectClass]:
    return [
        "person",
        "car",
        "bus",
        "van",
        "truck",
        "motorcycle",
        "bicycle",
    ]


class SafeCameraRequest(StrictRequestModel):
    @model_validator(mode="before")
    @classmethod
    def reject_unsafe_fields(cls, value: object) -> object:
        if isinstance(value, dict):
            unsafe = FORBIDDEN_CAMERA_FIELD_NAMES.intersection(value)
            if unsafe:
                raise ValueError(
                    f"unsafe camera fields are not accepted: {', '.join(sorted(unsafe))}"
                )
        return value


class CameraCreateRequest(SafeCameraRequest):
    edge_device_id: uuid.UUID
    site_id: uuid.UUID | None = None
    name: str = Field(min_length=1, max_length=255)
    location_name: str | None = Field(default=None, max_length=255)
    manufacturer: str | None = Field(default=None, max_length=100)
    model: str | None = Field(default=None, max_length=100)
    serial_fingerprint: str | None = Field(default=None, max_length=128)
    enabled: bool = True


class CameraUpdateRequest(SafeCameraRequest):
    edge_device_id: uuid.UUID | None = None
    site_id: uuid.UUID | None = None
    name: str | None = Field(default=None, min_length=1, max_length=255)
    location_name: str | None = Field(default=None, max_length=255)
    manufacturer: str | None = Field(default=None, max_length=100)
    model: str | None = Field(default=None, max_length=100)
    serial_fingerprint: str | None = Field(default=None, max_length=128)
    enabled: bool | None = None


class CameraResponse(StrictRequestModel):
    model_config = ConfigDict(from_attributes=True, extra="forbid")

    id: uuid.UUID
    organization_id: uuid.UUID
    edge_device_id: uuid.UUID
    site_id: uuid.UUID | None
    name: str
    location_name: str | None
    manufacturer: str | None
    model: str | None
    serial_fingerprint: str | None
    enabled: bool
    status: CameraHealthStatus
    last_health_report_at: datetime | None
    last_error_code: str | None
    last_error_summary: str | None
    latest_observed_fps: float | None
    latest_latency_ms: int | None
    latest_packet_loss_percent: float | None
    created_at: datetime
    updated_at: datetime
    deactivated_at: datetime | None


class PolygonPoint(StrictRequestModel):
    x: float
    y: float

    @field_validator("x", "y")
    @classmethod
    def normalized_coordinate(cls, value: float) -> float:
        if not 0.0 <= value <= 1.0:
            raise ValueError("coordinates must be normalized between 0 and 1")
        return value


class CountingLine(StrictRequestModel):
    id: str = Field(min_length=1, max_length=120, pattern=r"^[A-Za-z0-9_-]+$")
    target: CountingTarget
    direction: CountingDirection
    start: PolygonPoint
    end: PolygonPoint
    reverse_direction: bool = False

    @model_validator(mode="after")
    def validate_line(self) -> CountingLine:
        if self.start == self.end:
            raise ValueError("counting line start and end must differ")
        if self.target == "people" and self.direction not in {"entry", "exit"}:
            raise ValueError("people lines support entry or exit direction")
        return self


class ObjectDisplaySettings(StrictRequestModel):
    show_bounding_boxes: bool = True
    show_track_trails: bool = False
    show_counting_line: bool = True
    show_zones: bool = True
    show_confidence: bool = True
    show_track_ids: bool = True


class ObjectCountingSettings(StrictRequestModel):
    counting_enabled: bool = False
    counting_modes: list[ObjectCountingMode] = Field(
        default_factory=_default_object_counting_modes, min_length=1, max_length=3
    )
    count_classes: list[ObjectClass] = Field(
        default_factory=_default_object_classes,
        min_length=1,
        max_length=7,
    )
    confidence_thresholds: dict[ObjectClass, float] = Field(default_factory=dict)
    minimum_box_areas: dict[ObjectClass, float] = Field(default_factory=dict)
    lost_track_timeout_seconds: float = Field(default=2.0, ge=0.0, le=60.0)
    confirmation_hits: int = Field(default=2, ge=1, le=30)
    class_lock_hits: int = Field(default=3, ge=1, le=30)
    centroid_history_size: int = Field(default=32, ge=2, le=256)
    target_inference_fps: float = Field(default=2.0, gt=0.0, le=30.0)
    frame_border_margin: float = Field(default=0.04, ge=0.0, lt=0.5)
    frame_inner_margin: float = Field(default=0.08, gt=0.0, lt=0.5)
    display: ObjectDisplaySettings = Field(default_factory=ObjectDisplaySettings)

    @field_validator("count_classes")
    @classmethod
    def unique_classes(cls, value: list[ObjectClass]) -> list[ObjectClass]:
        if len(set(value)) != len(value):
            raise ValueError("count_classes must not contain duplicates")
        return value

    @field_validator("confidence_thresholds")
    @classmethod
    def bounded_thresholds(cls, value: dict[ObjectClass, float]) -> dict[ObjectClass, float]:
        if any(not 0.0 <= threshold <= 1.0 for threshold in value.values()):
            raise ValueError("confidence thresholds must be between zero and one")
        return value

    @field_validator("minimum_box_areas")
    @classmethod
    def bounded_areas(cls, value: dict[ObjectClass, float]) -> dict[ObjectClass, float]:
        if any(not 0.0 < area <= 1.0 for area in value.values()):
            raise ValueError("minimum box areas must be greater than zero and at most one")
        return value

    @model_validator(mode="after")
    def ordered_frame_margins(self) -> ObjectCountingSettings:
        if self.frame_inner_margin <= self.frame_border_margin:
            raise ValueError("frame_inner_margin must exceed frame_border_margin")
        return self


class CameraCountingConfigRequest(StrictRequestModel):
    lines: list[CountingLine] = Field(max_length=20)
    settings: ObjectCountingSettings | None = None


class CameraCountingConfigResponse(StrictRequestModel):
    camera_id: uuid.UUID
    lines: list[CountingLine]
    settings: ObjectCountingSettings


class ZoneCreateRequest(StrictRequestModel):
    name: str = Field(min_length=1, max_length=255)
    zone_type: ZoneKind
    normalized_polygon: list[PolygonPoint] = Field(min_length=3, max_length=20)
    enabled: bool = True
    crowd_threshold: int | None = Field(default=None, ge=1, le=10000)
    schedule_config: dict[str, Any] | None = None

    @field_validator("normalized_polygon")
    @classmethod
    def validate_polygon(cls, value: list[PolygonPoint]) -> list[PolygonPoint]:
        validate_normalized_polygon([point.model_dump() for point in value])
        return value


class ZoneUpdateRequest(StrictRequestModel):
    name: str | None = Field(default=None, min_length=1, max_length=255)
    zone_type: ZoneKind | None = None
    normalized_polygon: list[PolygonPoint] | None = Field(default=None, min_length=3, max_length=20)
    enabled: bool | None = None
    crowd_threshold: int | None = Field(default=None, ge=1, le=10000)
    schedule_config: dict[str, Any] | None = None

    @field_validator("normalized_polygon")
    @classmethod
    def validate_polygon(cls, value: list[PolygonPoint] | None) -> list[PolygonPoint] | None:
        if value is not None:
            validate_normalized_polygon([point.model_dump() for point in value])
        return value


class ZoneResponse(StrictRequestModel):
    id: uuid.UUID
    camera_id: uuid.UUID
    name: str
    zone_type: ZoneKind
    normalized_polygon: list[PolygonPoint]
    enabled: bool
    crowd_threshold: int | None
    schedule_config: dict[str, Any] | None
    created_at: datetime
    updated_at: datetime
    deactivated_at: datetime | None


class CameraHealthReportResponse(StrictRequestModel):
    id: uuid.UUID
    camera_id: uuid.UUID
    edge_device_id: uuid.UUID
    status: CameraHealthStatus
    received_at: datetime
    edge_observed_at: datetime | None
    observed_fps: float | None
    latency_ms: int | None
    packet_loss_percent: float | None
    error_code: str | None
    error_summary: str | None
    safe_metadata: dict[str, object] | None


class CameraHealthHistoryResponse(StrictRequestModel):
    camera: CameraResponse
    reports: list[CameraHealthReportResponse]


class EdgeCameraHealthItem(StrictRequestModel):
    report_id: uuid.UUID
    camera_id: uuid.UUID
    status: Literal["online", "degraded", "offline", "error"]
    edge_observed_at: datetime | None = None
    observed_fps: float | None = Field(default=None, ge=0, le=240)
    latency_ms: int | None = Field(default=None, ge=0, le=60000)
    packet_loss_percent: float | None = Field(default=None, ge=0, le=100)
    error_code: str | None = Field(default=None, max_length=100)
    error_summary: str | None = Field(default=None, max_length=500)
    safe_metadata: dict[str, object] | None = None

    @model_validator(mode="before")
    @classmethod
    def reject_unsafe_health_fields(cls, value: object) -> object:
        if isinstance(value, dict):
            unsafe = FORBIDDEN_CAMERA_FIELD_NAMES.intersection(value)
            if unsafe:
                raise ValueError("camera health cannot contain credentials or connection details")
        return value


class EdgeCameraHealthBatchRequest(StrictRequestModel):
    reports: list[EdgeCameraHealthItem] = Field(min_length=1, max_length=200)


class EdgeCameraHealthResult(StrictRequestModel):
    report_id: uuid.UUID
    camera_id: uuid.UUID
    accepted: bool
    status: str
    code: str | None = None


class EdgeCameraHealthBatchResponse(StrictRequestModel):
    accepted_count: int
    rejected_count: int
    results: list[EdgeCameraHealthResult]


class EdgeConfigCameraZone(StrictRequestModel):
    id: uuid.UUID
    name: str
    zone_type: ZoneKind
    normalized_polygon: list[PolygonPoint]
    crowd_threshold: int | None = None
    schedule_config: dict[str, Any] | None = None


class EdgeRecordingSettings(StrictRequestModel):
    enabled: bool
    segment_duration_seconds: int = Field(ge=2, le=600)
    retention_days: int = Field(ge=1, le=3650)
    record_audio: bool


class EdgeConfigCamera(StrictRequestModel):
    id: uuid.UUID
    site_id: uuid.UUID | None
    name: str
    location_name: str | None
    manufacturer: str | None
    model: str | None
    serial_fingerprint: str | None
    status: CameraHealthStatus
    zones: list[EdgeConfigCameraZone]
    model_assignments: list[EdgeModelAssignment] = Field(default_factory=list)

    people_intelligence: dict[str, Any] | None = None
    vehicle_intelligence: dict[str, Any] | None = None
    object_counting: ObjectCountingSettings | None = None
    recording: EdgeRecordingSettings | None = None


class EdgeConfigResponse(StrictRequestModel):
    config_revision: int
    organization_id: uuid.UUID
    edge_device_id: uuid.UUID
    unchanged: bool
    edge_device: dict[str, object]
    heartbeat_interval_seconds: int
    camera_health_expected_interval_seconds: int
    server_time: datetime
    cameras: list[EdgeConfigCamera]
