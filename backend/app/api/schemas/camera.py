from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import ConfigDict, Field, field_validator, model_validator

from app.api.schemas.common import StrictRequestModel
from app.db.validators import validate_normalized_polygon

CameraHealthStatus = Literal["pending", "online", "degraded", "offline", "error", "disabled"]
ZoneKind = Literal["restricted", "crowd", "entry_exit", "generic"]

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
    name: str = Field(min_length=1, max_length=255)
    location_name: str | None = Field(default=None, max_length=255)
    manufacturer: str | None = Field(default=None, max_length=100)
    model: str | None = Field(default=None, max_length=100)
    serial_fingerprint: str | None = Field(default=None, max_length=128)
    enabled: bool = True


class CameraUpdateRequest(SafeCameraRequest):
    edge_device_id: uuid.UUID | None = None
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


class ZoneCreateRequest(StrictRequestModel):
    name: str = Field(min_length=1, max_length=255)
    zone_type: ZoneKind
    normalized_polygon: list[PolygonPoint] = Field(min_length=3, max_length=20)
    enabled: bool = True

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


class EdgeConfigCamera(StrictRequestModel):
    id: uuid.UUID
    name: str
    location_name: str | None
    manufacturer: str | None
    model: str | None
    serial_fingerprint: str | None
    status: CameraHealthStatus
    zones: list[EdgeConfigCameraZone]


class EdgeConfigResponse(StrictRequestModel):
    config_revision: int
    unchanged: bool
    edge_device: dict[str, object]
    heartbeat_interval_seconds: int
    camera_health_expected_interval_seconds: int
    server_time: datetime
    cameras: list[EdgeConfigCamera]
