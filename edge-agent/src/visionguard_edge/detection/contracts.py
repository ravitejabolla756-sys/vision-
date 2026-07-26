"""
Phase 10A: Core data contracts and interfaces for computer vision.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Protocol, runtime_checkable

if TYPE_CHECKING:
    from visionguard_edge.rtsp import LocalFrame

# ---------------------------------------------------------------------------
# Core Data Contracts
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class FramePacket:
    """
    Metadata and image data packet for single video frame analysis.
    Decoupled representation of the frame target.
    """

    camera_id: uuid.UUID
    captured_at: float  # Unix timestamp in UTC
    sequence_number: int
    width: int
    height: int
    pixel_format: str  # e.g., "rgb24", "bgr24"
    buffer: bytes

    @classmethod
    def from_local_frame(cls, frame: LocalFrame) -> FramePacket:
        """Helper to construct from Task 9 LocalFrame."""
        return cls(
            camera_id=frame.camera_id,
            captured_at=frame.captured_utc,
            sequence_number=frame.sequence,
            width=frame.width,
            height=frame.height,
            pixel_format=frame.pixel_format,
            buffer=frame.buffer,
        )


@dataclass(frozen=True, slots=True)
class BoundingBox:
    """
    Bounding box in normalized or pixel coordinates.
    Standardized to x1, y1, x2, y2 coordinates.
    Coordinates are normalized [0.0, 1.0] if is_normalized is True,
    else raw pixel values.
    """

    x1: float
    y1: float
    x2: float
    y2: float
    is_normalized: bool = True

    def __post_init__(self) -> None:
        """Validate coordinates bounds."""
        if self.is_normalized:
            # Clamp to range [0.0, 1.0]
            # Coordinates must be valid
            if self.x1 > self.x2:
                raise ValueError(f"x1 ({self.x1}) cannot be greater than x2 ({self.x2})")
            if self.y1 > self.y2:
                raise ValueError(f"y1 ({self.y1}) cannot be greater than y2 ({self.y2})")

    def to_detection_box(self, confidence: float) -> dict[str, float]:
        """Convert to clipped detection box dictionary suitable for backend JSON validation."""
        x1 = max(0.0, min(1.0, float(self.x1)))
        y1 = max(0.0, min(1.0, float(self.y1)))
        x2 = max(0.0, min(1.0, float(self.x2)))
        y2 = max(0.0, min(1.0, float(self.y2)))

        x1, x2 = min(x1, x2), max(x1, x2)
        y1, y2 = min(y1, y2), max(y1, y2)

        w = x2 - x1
        h = y2 - y1

        if w < 1e-4:
            if x2 < 1.0 - 1e-4:
                x2 += 1e-4
                w = x2 - x1
            else:
                x1 -= 1e-4
                w = x2 - x1
        if h < 1e-4:
            if y2 < 1.0 - 1e-4:
                y2 += 1e-4
                h = y2 - y1
            else:
                y1 -= 1e-4
                h = y2 - y1

        return {
            "x": x1,
            "y": y1,
            "width": w,
            "height": h,
            "confidence": float(confidence),
        }


@dataclass(frozen=True, slots=True)
class Detection:
    """
    Individual object detection result.
    """

    class_id: int
    class_name: str
    confidence: float
    bounding_box: BoundingBox
    track_id: int | None = None
    attributes: dict[str, Any] | None = None
    keypoints: tuple[tuple[float, float, float], ...] | None = None


@dataclass(frozen=True, slots=True)
class InferenceResult:
    """
    Output package for a single frame inference run.
    Contains no secrets.
    """

    camera_id: uuid.UUID
    frame_timestamp: float
    model_name: str
    model_version: str
    inference_duration_ms: float
    detections: tuple[Detection, ...]
    warnings: tuple[str, ...] = ()


# ---------------------------------------------------------------------------
# Zone event (safe for cloud)
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class ZoneEvent:
    """
    An event decision produced by the zone rule engine.

    Every field here maps 1:1 to the backend EdgeEventIngestRequest schema.
    No RTSP URLs, credentials, raw frame bytes, or track IDs are present.
    """

    edge_event_id: str  # deterministic idempotency key for dedup on retry
    camera_id: uuid.UUID
    zone_id: uuid.UUID | None
    event_type: str  # "person" | "intrusion" | "crowd" | "boundary_crossing"
    confidence: float  # highest detection confidence for this event
    person_count: int | None
    occurred_at: float  # Unix UTC timestamp
    detection_boxes: list[dict[str, float]]  # [{x, y, width, height, confidence}, ...]
    metadata: dict[str, Any] | None = None


# ---------------------------------------------------------------------------
# Model Descriptors & Registry
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class ModelDescriptor:
    """
    Describes a local machine learning model artifact.
    """

    model_name: str
    model_version: str
    model_path: str
    expected_sha256: str | None = None
    input_width: int = 640
    input_height: int = 640


# ---------------------------------------------------------------------------
# Protocols (Interfaces)
# ---------------------------------------------------------------------------


@runtime_checkable
class ObjectDetector(Protocol):
    """
    Abstractions for Object Detectors.
    """

    @property
    def name(self) -> str: ...
    @property
    def version(self) -> str: ...

    def detect(self, packet: FramePacket) -> InferenceResult:
        """Run object detection on the provided frame packet."""
        ...


@runtime_checkable
class PoseDetector(Protocol):
    """
    Abstractions for Pose Estimation.
    """

    @property
    def name(self) -> str: ...
    @property
    def version(self) -> str: ...

    def estimate_pose(
        self, packet: FramePacket, detections: tuple[Detection, ...]
    ) -> InferenceResult:
        """Estimate pose for detected persons in the frame."""
        ...


@runtime_checkable
class ActionClassifier(Protocol):
    """
    Abstractions for Temporal Action Classification.
    """

    @property
    def name(self) -> str: ...
    @property
    def version(self) -> str: ...

    def classify_actions(self, packets: list[FramePacket], tracks: list[Any]) -> InferenceResult:
        """Classify temporal actions across a sequence of frames."""
        ...


@runtime_checkable
class InferenceRuntime(Protocol):
    """
    Abstraction for the underlying Execution/Inference Engine (e.g., ONNX Runtime).
    """

    def initialize(self, descriptor: ModelDescriptor) -> None:
        """Initialize and warm up runtime with descriptor."""
        ...

    def run_inference(self, inputs: dict[str, Any]) -> Any:
        """Execute raw model inference."""
        ...

    def get_info(self) -> dict[str, Any]:
        """Return execution provider information and health status."""
        ...


class ModelRegistry:
    """
    Registry for managing model descriptors and active models.
    """

    def __init__(self) -> None:
        self._descriptors: dict[str, ModelDescriptor] = {}

    def register(self, descriptor: ModelDescriptor) -> None:
        self._descriptors[descriptor.model_name] = descriptor

    def get(self, model_name: str) -> ModelDescriptor | None:
        return self._descriptors.get(model_name)


# ---------------------------------------------------------------------------
# Error Types
# ---------------------------------------------------------------------------


class DetectorError(RuntimeError):
    """Base class for detector errors. Message must not contain RTSP URLs."""


class DetectorNotAvailableError(DetectorError):
    """Model file is missing, checksum mismatches, or inference providers failed."""


class DetectorInferenceError(DetectorError):
    """Inference failed for a specific frame. Bounded safe message only."""


# ---------------------------------------------------------------------------
# Tracking Contracts
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class TrackedObjectState:
    """
    State of an active or lost track inside the Edge Agent tracking adapter.
    """

    track_id: int
    bounding_box: BoundingBox
    confidence: float
    class_id: int
    class_name: str
    is_lost: bool
    first_seen: float  # monotonic or UTC timestamp
    last_seen: float  # monotonic or UTC timestamp
    keypoints: tuple[tuple[float, float, float], ...] | None = None


@runtime_checkable
class MultiObjectTracker(Protocol):
    """
    Stable multi-object tracker protocol.
    Defines interface for update and reset.
    """

    def update(
        self, detections: tuple[Detection, ...], timestamp: float
    ) -> tuple[TrackedObjectState, ...]:
        """Update tracking state with new detections from a frame."""
        ...

    def reset(self) -> None:
        """Reset internal tracking state (e.g., on camera reconnect)."""
        ...
