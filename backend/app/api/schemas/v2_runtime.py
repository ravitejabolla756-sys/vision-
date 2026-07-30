from __future__ import annotations

import math
import uuid
from datetime import datetime

from pydantic import ConfigDict, Field, field_validator, model_validator

from app.api.schemas.common import StrictRequestModel


class RuntimeTelemetryItem(StrictRequestModel):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "camera_id": "4248ff0d-ac59-4630-a425-e7244b1db29f",
                    "sampled_at": "2026-07-29T12:00:00Z",
                    "provider": "openvino",
                    "active_device": "GPU.0",
                    "model_name": "yolov8n",
                    "model_version": "1.0.0",
                    "tracker_name": "bytetrack-compatible-iou",
                    "fallback_used": False,
                    "inference_fps": 8.0,
                    "inference_latency_p95_ms": 45.2,
                    "frame_age_p95_ms": 110.0,
                    "dropped_frames": 12,
                    "queue_depth": 0,
                }
            ]
        }
    )

    camera_id: uuid.UUID | None = None
    sampled_at: datetime
    provider: str = Field(min_length=1, max_length=80)
    active_device: str | None = Field(default=None, max_length=120)
    model_name: str | None = Field(default=None, max_length=120)
    model_version: str | None = Field(default=None, max_length=120)
    tracker_name: str | None = Field(default=None, max_length=120)
    fallback_used: bool = False
    inference_fps: float | None = Field(default=None, ge=0, le=1000)
    inference_latency_p95_ms: float | None = Field(default=None, ge=0, le=600000)
    frame_age_p95_ms: float | None = Field(default=None, ge=0, le=600000)
    dropped_frames: int | None = Field(default=None, ge=0)
    queue_depth: int | None = Field(default=None, ge=0, le=1000000)
    cpu_percent: float | None = Field(default=None, ge=0, le=100)
    memory_mb: float | None = Field(default=None, ge=0)
    gpu_percent: float | None = Field(default=None, ge=0, le=100)
    gpu_memory_mb: float | None = Field(default=None, ge=0)
    error_code: str | None = Field(default=None, max_length=100)

    @field_validator(
        "inference_fps",
        "inference_latency_p95_ms",
        "frame_age_p95_ms",
        "cpu_percent",
        "memory_mb",
        "gpu_percent",
        "gpu_memory_mb",
    )
    @classmethod
    def finite_metrics(cls, value: float | None) -> float | None:
        if value is not None and not math.isfinite(value):
            raise ValueError("telemetry metrics must be finite")
        return value


class RuntimeTelemetryIngestRequest(StrictRequestModel):
    samples: list[RuntimeTelemetryItem] = Field(min_length=1, max_length=200)

    @model_validator(mode="before")
    @classmethod
    def reject_sensitive_fields(cls, value: object) -> object:
        if isinstance(value, dict):
            forbidden = {
                "organization_id",
                "edge_device_id",
                "rtsp_url",
                "credentials",
                "raw_frames",
                "raw_tensors",
            }
            if forbidden.intersection(value):
                raise ValueError("runtime telemetry accepts safe measurements only")
        return value


class RuntimeTelemetryResponse(StrictRequestModel):
    model_config = ConfigDict(from_attributes=True, extra="forbid")

    id: uuid.UUID
    organization_id: uuid.UUID
    edge_device_id: uuid.UUID
    camera_id: uuid.UUID | None
    sampled_at: datetime
    provider: str
    active_device: str | None
    model_name: str | None
    model_version: str | None
    tracker_name: str | None
    fallback_used: bool
    inference_fps: float | None
    inference_latency_p95_ms: float | None
    frame_age_p95_ms: float | None
    dropped_frames: int | None
    queue_depth: int | None
    cpu_percent: float | None
    memory_mb: float | None
    gpu_percent: float | None
    gpu_memory_mb: float | None
    error_code: str | None = Field(
        max_length=100,
        pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,99}$",
    )
    created_at: datetime
    updated_at: datetime
