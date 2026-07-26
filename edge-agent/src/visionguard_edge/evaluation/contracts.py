from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class EvaluationClass(StrEnum):
    PERSON = "person"
    BICYCLE = "bicycle"
    MOTORCYCLE = "motorcycle"
    CAR = "car"
    BUS = "bus"
    TRUCK = "truck"
    HELMET = "helmet"
    NO_HELMET = "no_helmet"
    SAFETY_VEST = "safety_vest"
    NO_SAFETY_VEST = "no_safety_vest"


class EventClass(StrEnum):
    CROWD = "crowd"
    INTRUSION = "intrusion"
    HELMET_VIOLATION = "helmet_violation"
    PPE_VIOLATION = "ppe_violation"
    FIGHT = "fight"
    FALL = "fall"
    FIRE = "fire"
    SMOKE = "smoke"
    LOITERING = "loitering"
    BOUNDARY_CROSSING = "boundary_crossing"
    VEHICLE_COUNT = "vehicle_count"
    VEHICLE_COUNT_THRESHOLD = "vehicle_count_threshold"
    WRONG_DIRECTION_CANDIDATE = "wrong_direction_candidate"
    STOPPED_VEHICLE_CANDIDATE = "stopped_vehicle_candidate"
    PARKING_OCCUPANCY = "parking_occupancy"
    CONGESTION_CANDIDATE = "congestion_candidate"
    RESTRICTED_VEHICLE_CANDIDATE = "restricted_vehicle_candidate"


class OcclusionState(StrEnum):
    NONE = "none"
    PARTIAL = "partial"
    HEAVY = "heavy"
    UNKNOWN = "unknown"


class CrossingDirection(StrEnum):
    ENTRY = "entry"
    EXIT = "exit"


class Box(BaseModel):
    model_config = ConfigDict(extra="forbid")

    x: float = Field(ge=0.0, le=1.0)
    y: float = Field(ge=0.0, le=1.0)
    width: float = Field(gt=0.0, le=1.0)
    height: float = Field(gt=0.0, le=1.0)

    @model_validator(mode="after")
    def validate_bounds(self) -> Box:
        if self.x + self.width > 1.0 or self.y + self.height > 1.0:
            raise ValueError("box must remain within normalized frame bounds")
        return self

    @property
    def x2(self) -> float:
        return self.x + self.width

    @property
    def y2(self) -> float:
        return self.y + self.height

    def center(self) -> tuple[float, float]:
        return self.x + self.width / 2.0, self.y + self.height / 2.0


class IgnoreRegion(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    box: Box
    reason: str = Field(max_length=120)


class GroundTruthObject(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    class_name: EvaluationClass
    box: Box
    anonymous_track_id: str | None = Field(default=None, max_length=120)
    zone_ids: list[str] = Field(default_factory=list)
    occlusion: OcclusionState = OcclusionState.UNKNOWN
    ignore: bool = False


class FrameAnnotation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    frame_number: int | None = Field(default=None, ge=0)
    timestamp_ms: int | None = Field(default=None, ge=0)
    objects: list[GroundTruthObject] = Field(default_factory=list)
    ignore_regions: list[IgnoreRegion] = Field(default_factory=list)

    @model_validator(mode="after")
    def require_frame_number_or_timestamp(self) -> FrameAnnotation:
        if self.frame_number is None and self.timestamp_ms is None:
            raise ValueError("frame_number or timestamp_ms is required")
        return self

    @property
    def key(self) -> str:
        if self.frame_number is not None:
            return f"frame:{self.frame_number}"
        return f"time:{self.timestamp_ms}"


class GroundTruthTrack(BaseModel):
    model_config = ConfigDict(extra="forbid")

    anonymous_track_id: str = Field(max_length=120)
    class_name: EvaluationClass
    first_frame_number: int | None = Field(default=None, ge=0)
    last_frame_number: int | None = Field(default=None, ge=0)
    notes: str | None = Field(default=None, max_length=500)


class GroundTruthLineCrossing(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    anonymous_track_id: str = Field(max_length=120)
    line_id: str
    direction: CrossingDirection
    frame_number: int | None = Field(default=None, ge=0)
    timestamp_ms: int | None = Field(default=None, ge=0)

    @model_validator(mode="after")
    def require_frame_number_or_timestamp(self) -> GroundTruthLineCrossing:
        if self.frame_number is None and self.timestamp_ms is None:
            raise ValueError("frame_number or timestamp_ms is required")
        return self


class GroundTruthEvent(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    event_type: EventClass
    camera_id: str | None = None
    zone_id: str | None = None
    start_frame_number: int | None = Field(default=None, ge=0)
    end_frame_number: int | None = Field(default=None, ge=0)
    start_timestamp_ms: int | None = Field(default=None, ge=0)
    end_timestamp_ms: int | None = Field(default=None, ge=0)
    severity: Literal["low", "medium", "high", "critical"] | None = None


class VideoSequence(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    video_path: str
    license: str | None = Field(default=None, max_length=200)
    width: int | None = Field(default=None, gt=0)
    height: int | None = Field(default=None, gt=0)
    fps: float | None = Field(default=None, gt=0)
    frame_count: int | None = Field(default=None, gt=0)
    annotations: list[FrameAnnotation] = Field(default_factory=list)
    tracks: list[GroundTruthTrack] = Field(default_factory=list)
    line_crossings: list[GroundTruthLineCrossing] = Field(default_factory=list)
    events: list[GroundTruthEvent] = Field(default_factory=list)


class EvaluationDataset(BaseModel):
    model_config = ConfigDict(extra="forbid")

    format: Literal["visionos-eval-coco-mot-v1"] = "visionos-eval-coco-mot-v1"
    dataset_id: str
    dataset_version: str
    created_at: datetime | None = None
    source_policy: str = Field(
        default="local_licensed_or_explicitly_approved",
        max_length=120,
    )
    sequences: list[VideoSequence]


class ModelPrediction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    sequence_id: str
    frame_number: int | None = Field(default=None, ge=0)
    timestamp_ms: int | None = Field(default=None, ge=0)
    class_name: EvaluationClass
    confidence: float = Field(ge=0.0, le=1.0)
    box: Box

    @model_validator(mode="after")
    def require_frame_number_or_timestamp(self) -> ModelPrediction:
        if self.frame_number is None and self.timestamp_ms is None:
            raise ValueError("frame_number or timestamp_ms is required")
        return self

    @property
    def frame_key(self) -> str:
        if self.frame_number is not None:
            return f"frame:{self.frame_number}"
        return f"time:{self.timestamp_ms}"


class TrackPrediction(ModelPrediction):
    track_id: str = Field(max_length=120)


class CountPrediction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    sequence_id: str
    frame_number: int | None = Field(default=None, ge=0)
    timestamp_ms: int | None = Field(default=None, ge=0)
    camera_id: str | None = None
    zone_id: str | None = None
    occupancy: int | None = Field(default=None, ge=0)
    entries: int | None = Field(default=None, ge=0)
    exits: int | None = Field(default=None, ge=0)
    vehicle_class: EvaluationClass | None = None
    direction: str | None = Field(default=None, max_length=40)

    @model_validator(mode="after")
    def require_frame_number_or_timestamp(self) -> CountPrediction:
        if self.frame_number is None and self.timestamp_ms is None:
            raise ValueError("frame_number or timestamp_ms is required")
        return self


class EventPrediction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    sequence_id: str
    event_type: EventClass
    confidence: float = Field(ge=0.0, le=1.0)
    camera_id: str | None = None
    zone_id: str | None = None
    start_frame_number: int | None = Field(default=None, ge=0)
    end_frame_number: int | None = Field(default=None, ge=0)
    start_timestamp_ms: int | None = Field(default=None, ge=0)
    end_timestamp_ms: int | None = Field(default=None, ge=0)

    @model_validator(mode="after")
    def require_start_frame_or_timestamp(self) -> EventPrediction:
        if self.start_frame_number is None and self.start_timestamp_ms is None:
            raise ValueError("start_frame_number or start_timestamp_ms is required")
        return self


class PerformanceMetrics(BaseModel):
    model_config = ConfigDict(extra="forbid")

    model_load_time_ms: float | None = Field(default=None, ge=0.0)
    warmup_time_ms: float | None = Field(default=None, ge=0.0)
    average_inference_latency_ms: float | None = Field(default=None, ge=0.0)
    p50_latency_ms: float | None = Field(default=None, ge=0.0)
    p95_latency_ms: float | None = Field(default=None, ge=0.0)
    p99_latency_ms: float | None = Field(default=None, ge=0.0)
    achieved_inference_fps: float | None = Field(default=None, ge=0.0)
    average_frame_age_ms: float | None = Field(default=None, ge=0.0)
    frames_dropped: int | None = Field(default=None, ge=0)
    max_queue_depth: int | None = Field(default=None, ge=0)
    average_cpu_percent: float | None = Field(default=None, ge=0.0)
    average_gpu_percent: float | None = Field(default=None, ge=0.0)
    peak_memory_mb: float | None = Field(default=None, ge=0.0)
    stream_restart_time_ms: float | None = Field(default=None, ge=0.0)


class EvaluationPredictionSet(BaseModel):
    model_config = ConfigDict(extra="forbid")

    format: Literal["visionos-eval-predictions-v1"] = "visionos-eval-predictions-v1"
    model_name: str = Field(max_length=120)
    model_version: str = Field(max_length=120)
    model_checksum: str | None = Field(default=None, max_length=128)
    runtime_provider: str | None = Field(default=None, max_length=120)
    detections: list[ModelPrediction] = Field(default_factory=list)
    tracks: list[TrackPrediction] = Field(default_factory=list)
    counts: list[CountPrediction] = Field(default_factory=list)
    events: list[EventPrediction] = Field(default_factory=list)
    performance: PerformanceMetrics = Field(default_factory=PerformanceMetrics)


class QualityGateConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    max_visible_count_mae: float | None = Field(default=None, ge=0.0)
    min_entry_precision: float | None = Field(default=None, ge=0.0, le=1.0)
    min_exit_precision: float | None = Field(default=None, ge=0.0, le=1.0)
    max_false_alerts_per_camera_hour: float | None = Field(default=None, ge=0.0)
    max_p95_latency_ms: float | None = Field(default=None, ge=0.0)
    max_dropped_frame_percentage: float | None = Field(default=None, ge=0.0, le=100.0)


class EvaluationRun(BaseModel):
    model_config = ConfigDict(extra="forbid")

    run_id: str
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    task: Literal["detection", "tracking", "counting", "events", "report"]
    dataset_id: str
    dataset_version: str
    model_name: str | None = None
    model_version: str | None = None
    model_checksum: str | None = None
    thresholds: dict[str, float] = Field(default_factory=dict)
    hardware: dict[str, str] = Field(default_factory=dict)
    runtime_provider: str | None = None
    deterministic_seed: int | None = None
    max_frames: int | None = Field(default=None, gt=0)
    gate_config: QualityGateConfig = Field(default_factory=QualityGateConfig)


class GateOutcome(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    threshold: float
    observed: float | None
    passed: bool | None
    reason: str


class EvaluationResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    run: EvaluationRun
    metrics: dict[str, Any]
    gate_outcomes: list[GateOutcome] = Field(default_factory=list)
    known_limitations: list[str] = Field(default_factory=list)
    failed_sequences: list[str] = Field(default_factory=list)
    compared_to_run_id: str | None = None

    @field_validator("metrics")
    @classmethod
    def reject_empty_metrics(cls, value: dict[str, Any]) -> dict[str, Any]:
        if not value:
            raise ValueError("evaluation metrics cannot be empty")
        return value
