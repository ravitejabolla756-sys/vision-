from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator


class ConfigCacheError(RuntimeError):
    pass


class CachedPoint(BaseModel):
    model_config = ConfigDict(extra="forbid")

    x: float = Field(ge=0.0, le=1.0)
    y: float = Field(ge=0.0, le=1.0)


class CachedVector(BaseModel):
    model_config = ConfigDict(extra="forbid")

    x: float = Field(ge=-1.0, le=1.0)
    y: float = Field(ge=-1.0, le=1.0)


class CachedPerspectiveBand(BaseModel):
    model_config = ConfigDict(extra="forbid")

    y_min: float = Field(ge=0.0, le=1.0)
    y_max: float = Field(ge=0.0, le=1.0)
    min_width: float = Field(gt=0.0, le=1.0)
    min_height: float = Field(gt=0.0, le=1.0)

    @field_validator("y_max")
    @classmethod
    def validate_order(cls, value: float, info: Any) -> float:
        y_min = info.data.get("y_min")
        if isinstance(y_min, float) and value < y_min:
            raise ValueError("y_max must be greater than or equal to y_min")
        return value


class CachedLineCrossing(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(min_length=1, max_length=120)
    direction: Literal["entry", "exit"]
    start: CachedPoint
    end: CachedPoint
    direction_vector: CachedVector
    minimum_track_age_seconds: float = Field(default=0.5, ge=0.0, le=60.0)
    minimum_movement_distance: float = Field(default=0.03, gt=0.0, le=1.0)
    debounce_seconds: float = Field(default=1.0, ge=0.0, le=60.0)
    cooldown_seconds: float = Field(default=10.0, ge=0.0, le=3600.0)
    occlusion_tolerance_seconds: float = Field(default=2.0, ge=0.0, le=60.0)
    duplicate_spatial_tolerance: float = Field(default=0.06, ge=0.0, le=1.0)


class CachedVehicleLineCrossing(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(min_length=1, max_length=120)
    direction: Literal["entry", "exit", "forward", "reverse"]
    start: CachedPoint
    end: CachedPoint
    direction_vector: CachedVector
    allowed_classes: list[str] = Field(default_factory=list)
    minimum_track_age_seconds: float = Field(default=0.2, ge=0.0, le=60.0)
    minimum_movement_distance: float = Field(default=0.04, gt=0.0, le=1.0)
    cooldown_seconds: float = Field(default=5.0, ge=0.0, le=3600.0)
    duplicate_spatial_tolerance: float = Field(default=0.06, ge=0.0, le=1.0)


class CachedVehicleIntelligence(BaseModel):
    model_config = ConfigDict(extra="forbid")

    allowed_classes: list[str] = Field(
        default_factory=lambda: ["bicycle", "motorcycle", "car", "bus", "truck"]
    )
    confidence_threshold: float | None = Field(default=None, ge=0.0, le=1.0)
    minimum_vehicle_width: float = Field(default=0.015, gt=0.0, le=1.0)
    minimum_vehicle_height: float = Field(default=0.015, gt=0.0, le=1.0)
    minimum_vehicle_area: float = Field(default=0.0002, gt=0.0, le=1.0)
    detection_region: list[dict[str, float]] | None = None
    ignore_polygons: list[list[dict[str, float]]] = Field(default_factory=list)
    duplicate_iou_threshold: float = Field(default=0.82, ge=0.0, le=1.0)
    minimum_track_confidence: float = Field(default=0.15, ge=0.0, le=1.0)
    maximum_lost_seconds: float = Field(default=3.0, ge=0.0, le=60.0)
    initial_parked_occupancy: int = Field(default=0, ge=0)
    bucket_seconds: int = Field(default=3600, gt=0, le=86400)
    lines: list[CachedVehicleLineCrossing] = Field(default_factory=list)
    count_threshold: int | None = Field(default=None, ge=1, le=100000)
    count_persistence_seconds: float = Field(default=5.0, ge=0.0, le=3600.0)
    count_cooldown_seconds: float = Field(default=60.0, ge=0.0, le=3600.0)
    stopped_duration_seconds: float = Field(default=10.0, ge=0.0, le=3600.0)
    stopped_speed_threshold: float = Field(default=0.004, ge=0.0, le=1.0)
    stopped_cooldown_seconds: float = Field(default=60.0, ge=0.0, le=3600.0)
    parking_occupancy_threshold: int | None = Field(default=None, ge=1, le=100000)
    parking_persistence_seconds: float = Field(default=5.0, ge=0.0, le=3600.0)
    parking_cooldown_seconds: float = Field(default=60.0, ge=0.0, le=3600.0)
    congestion_threshold: int | None = Field(default=None, ge=1, le=100000)
    congestion_persistence_seconds: float = Field(default=10.0, ge=0.0, le=3600.0)
    congestion_cooldown_seconds: float = Field(default=60.0, ge=0.0, le=3600.0)
    restricted_cooldown_seconds: float = Field(default=60.0, ge=0.0, le=3600.0)


class CachedPeopleIntelligence(BaseModel):
    model_config = ConfigDict(extra="forbid")

    confidence_threshold: float | None = Field(default=None, ge=0.0, le=1.0)
    minimum_person_width: float = Field(default=0.01, gt=0.0, le=1.0)
    minimum_person_height: float = Field(default=0.02, gt=0.0, le=1.0)
    minimum_person_area: float = Field(default=0.0002, gt=0.0, le=1.0)
    detection_region: list[dict[str, float]] | None = None
    ignore_polygons: list[list[dict[str, float]]] = Field(default_factory=list)
    perspective_bands: list[CachedPerspectiveBand] = Field(default_factory=list)
    duplicate_iou_threshold: float = Field(default=0.85, ge=0.0, le=1.0)
    minimum_track_confidence: float = Field(default=0.2, ge=0.0, le=1.0)
    maximum_lost_seconds: float = Field(default=2.0, ge=0.0, le=60.0)
    initial_occupancy: int = Field(default=0, ge=0)
    lines: list[CachedLineCrossing] = Field(default_factory=list)


_OBJECT_CLASSES = {
    "person",
    "car",
    "bus",
    "van",
    "truck",
    "motorcycle",
    "bicycle",
}


def _default_counting_modes() -> list[Literal["frame_entry", "line_crossing", "zone_entry"]]:
    return ["line_crossing"]


class CachedObjectDisplaySettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    show_bounding_boxes: bool = True
    show_track_trails: bool = False
    show_counting_line: bool = True
    show_zones: bool = True
    show_confidence: bool = True
    show_track_ids: bool = True


class CachedObjectCounting(BaseModel):
    model_config = ConfigDict(extra="forbid")

    counting_enabled: bool = False
    counting_modes: list[Literal["frame_entry", "line_crossing", "zone_entry"]] = Field(
        default_factory=_default_counting_modes, min_length=1, max_length=3
    )
    count_classes: list[str] = Field(
        default_factory=lambda: [
            "person",
            "car",
            "bus",
            "van",
            "truck",
            "motorcycle",
            "bicycle",
        ],
        min_length=1,
        max_length=7,
    )
    confidence_thresholds: dict[str, float] = Field(default_factory=dict)
    minimum_box_areas: dict[str, float] = Field(default_factory=dict)
    lost_track_timeout_seconds: float = Field(default=2.0, ge=0.0, le=60.0)
    confirmation_hits: int = Field(default=2, ge=1, le=30)
    class_lock_hits: int = Field(default=3, ge=1, le=30)
    centroid_history_size: int = Field(default=32, ge=2, le=256)
    target_inference_fps: float = Field(default=2.0, gt=0.0, le=30.0)
    frame_border_margin: float = Field(default=0.04, ge=0.0, lt=0.5)
    frame_inner_margin: float = Field(default=0.08, gt=0.0, lt=0.5)
    display: CachedObjectDisplaySettings = Field(default_factory=CachedObjectDisplaySettings)

    @field_validator("count_classes")
    @classmethod
    def validate_count_classes(cls, value: list[str]) -> list[str]:
        if len(set(value)) != len(value) or any(item not in _OBJECT_CLASSES for item in value):
            raise ValueError("count_classes must contain unique supported object classes")
        return value

    @field_validator("confidence_thresholds")
    @classmethod
    def validate_thresholds(cls, value: dict[str, float]) -> dict[str, float]:
        if any(key not in _OBJECT_CLASSES for key in value):
            raise ValueError("confidence_thresholds contains an unsupported object class")
        if any(not 0.0 <= threshold <= 1.0 for threshold in value.values()):
            raise ValueError("confidence thresholds must be between zero and one")
        return value

    @field_validator("minimum_box_areas")
    @classmethod
    def validate_areas(cls, value: dict[str, float]) -> dict[str, float]:
        if any(key not in _OBJECT_CLASSES for key in value):
            raise ValueError("minimum_box_areas contains an unsupported object class")
        if any(not 0.0 < area <= 1.0 for area in value.values()):
            raise ValueError("minimum box areas must be greater than zero and at most one")
        return value

    @model_validator(mode="after")
    def validate_frame_margins(self) -> CachedObjectCounting:
        if self.frame_inner_margin <= self.frame_border_margin:
            raise ValueError("frame_inner_margin must exceed frame_border_margin")
        return self


class CachedZone(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: str
    site_id: str | None = None
    name: str
    zone_type: str
    normalized_polygon: list[dict[str, float]]
    crowd_threshold: int | None = None
    crowd_persistence_seconds: float = Field(default=3.0, ge=0.0)
    crowd_cooldown_seconds: float = Field(default=30.0, ge=0.0)
    crowd_min_track_confidence: float = Field(default=0.3, ge=0.0, le=1.0)
    intrusion_min_persistence_seconds: float = Field(default=1.0, ge=0.0)
    loitering_threshold_seconds: float = Field(default=15.0, ge=0.0)
    track_loss_tolerance_seconds: float = Field(default=2.0, ge=0.0)
    schedule_config: dict[str, object] | None = None


class CachedModelAssignment(BaseModel):
    model_config = ConfigDict(extra="forbid")

    assignment_id: str
    detection_pack: str = Field(min_length=1, max_length=80)
    rollout_mode: Literal["active", "shadow", "canary"]
    alerts_enabled: bool
    model_id: str
    model_name: str = Field(min_length=1, max_length=120)
    model_type: str = Field(min_length=1, max_length=80)
    version: str = Field(min_length=1, max_length=120)
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    runtime: str = Field(min_length=1, max_length=80)
    input_shape: list[Any] = Field(min_length=1, max_length=8)
    output_contract: dict[str, Any]
    supported_classes: list[str] = Field(min_length=1, max_length=200)
    license: str = Field(min_length=1, max_length=255)
    dataset_version: str = Field(min_length=1, max_length=120)
    evaluation_report_version: str | None = Field(default=None, max_length=120)
    target_hardware: list[str] = Field(min_length=1, max_length=40)

    @model_validator(mode="after")
    def enforce_shadow_suppression(self) -> CachedModelAssignment:
        if self.rollout_mode == "shadow" and self.alerts_enabled:
            raise ValueError("shadow assignments must never enable live alerts")
        if self.rollout_mode in {"active", "canary"} and not self.alerts_enabled:
            raise ValueError("live and canary assignments must enable alerts")
        return self


class CachedRecordingSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    enabled: bool = False
    segment_duration_seconds: int = Field(default=10, ge=2, le=600)
    retention_days: int = Field(default=30, ge=1, le=3650)
    record_audio: bool = False


class CachedCamera(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    site_id: str | None = None
    name: str
    location_name: str | None = None
    status: str
    zones: list[CachedZone] = Field(default_factory=list)
    people_intelligence: CachedPeopleIntelligence | None = None
    vehicle_intelligence: CachedVehicleIntelligence | None = None
    object_counting: CachedObjectCounting | None = None
    recording: CachedRecordingSettings | None = None
    model_assignments: list[CachedModelAssignment] = Field(default_factory=list)

    def live_assignment(self, detection_pack: str) -> CachedModelAssignment | None:
        return next(
            (
                item
                for item in self.model_assignments
                if item.detection_pack == detection_pack and item.alerts_enabled
            ),
            None,
        )

    def shadow_assignments(self, detection_pack: str) -> list[CachedModelAssignment]:
        return [
            item
            for item in self.model_assignments
            if item.detection_pack == detection_pack and item.rollout_mode == "shadow"
        ]


class EdgeConfigCache(BaseModel):
    model_config = ConfigDict(extra="forbid")

    config_revision: int = Field(ge=0)
    server_time: str
    organization_id: str | None = None
    edge_device_id: str | None = None
    cameras: list[CachedCamera] = Field(default_factory=list)


def default_config_cache_path() -> Path:
    if os.name == "nt":
        base = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
        return base / "VisionGuard" / "edge-agent" / "config.json"
    base = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
    return base / "visionguard" / "edge-agent" / "config.json"


class ConfigCacheStore:
    def __init__(self, path: Path | None = None) -> None:
        self.path = path or default_config_cache_path()

    def exists(self) -> bool:
        return self.path.is_file()

    def load(self) -> EdgeConfigCache | None:
        try:
            payload = json.loads(self.path.read_text(encoding="utf-8"))
            return EdgeConfigCache.model_validate(payload)
        except FileNotFoundError:
            return None
        except (OSError, ValueError, ValidationError) as exc:
            raise ConfigCacheError("The local Edge configuration cache is invalid.") from exc

    def save(self, cache: EdgeConfigCache) -> bool:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = cache.model_dump(mode="json")
        new_content = json.dumps(payload, separators=(",", ":"), sort_keys=True)
        if self.exists():
            try:
                if self.path.read_text(encoding="utf-8") == new_content:
                    return False
            except OSError:
                pass
        temporary_path: Path | None = None
        try:
            descriptor, raw_path = tempfile.mkstemp(
                prefix=f".{self.path.name}.",
                suffix=".tmp",
                dir=self.path.parent,
            )
            temporary_path = Path(raw_path)
            with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
                handle.write(new_content)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temporary_path, self.path)
            return True
        finally:
            if temporary_path is not None and temporary_path.exists():
                temporary_path.unlink()

    @staticmethod
    def from_cloud_payload(payload: dict[str, Any]) -> EdgeConfigCache:
        allowed_camera_keys = {
            "id",
            "site_id",
            "name",
            "location_name",
            "status",
            "zones",
            "people_intelligence",
            "vehicle_intelligence",
            "object_counting",
            "recording",
            "model_assignments",
        }
        sanitized_cameras = []
        for cam in payload.get("cameras", []):
            if isinstance(cam, dict):
                sanitized_cameras.append({k: v for k, v in cam.items() if k in allowed_camera_keys})
            else:
                sanitized_cameras.append(cam)
        return EdgeConfigCache.model_validate(
            {
                "config_revision": payload["config_revision"],
                "server_time": payload["server_time"],
                "organization_id": payload.get("organization_id"),
                "edge_device_id": payload.get("edge_device_id"),
                "cameras": sanitized_cameras,
            }
        )
