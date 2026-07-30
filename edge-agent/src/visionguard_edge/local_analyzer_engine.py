from __future__ import annotations

import math
import statistics
import threading
import time
import uuid
from collections import deque
from pathlib import Path
from typing import Protocol

from visionguard_edge.config import EdgeSettings
from visionguard_edge.detection.contracts import (
    DetectorProviderStatus,
    FramePacket,
    InferenceResult,
    TrackedObjectState,
)
from visionguard_edge.detection.counting import (
    MultiCameraObjectCounter,
    MultiClassCountingConfig,
    ObjectCountingLine,
)
from visionguard_edge.detection.multiclass import (
    DEFAULT_CONFIDENCE_THRESHOLDS,
    DEFAULT_MINIMUM_AREAS,
    OBJECT_CLASSES,
    MultiClassDetectionConfig,
    ObjectClass,
    filter_multiclass_detections,
)
from visionguard_edge.detection.trackers import ByteTrackTracker
from visionguard_edge.detectors.factory import select_object_detector
from visionguard_edge.hardware import hardware_profile

Point = tuple[float, float]


class LocalAnalyzerConfigurationError(RuntimeError):
    """Safe local-analyzer configuration failure."""


class LocalAnalyzerInferenceError(RuntimeError):
    """Safe local-analyzer frame failure."""


class DetectorLike(Protocol):
    @property
    def name(self) -> str: ...

    @property
    def version(self) -> str: ...

    def detect(self, packet: FramePacket) -> InferenceResult: ...


class LocalAnalyzerEngine:
    """Shared-provider, canonical tracking and counting engine for one local source."""

    _CAMERA_ID = uuid.UUID("00000000-0000-0000-0000-000000000001")

    def __init__(
        self,
        detector: DetectorLike,
        *,
        provider_status: DetectorProviderStatus | None = None,
        detection_config: MultiClassDetectionConfig | None = None,
        inference_fps: float = 2.0,
        minimum_confirmed_hits: int = 2,
        match_threshold: float = 0.8,
        maximum_lost_seconds: float = 2.0,
        class_lock_hits: int = 3,
        centroid_history_size: int = 32,
    ) -> None:
        self.detector = detector
        self.provider_status = provider_status or _fallback_provider_status(detector)
        self.detection_config = detection_config or MultiClassDetectionConfig()
        self.inference_fps = inference_fps
        self.minimum_confirmed_hits = minimum_confirmed_hits
        self.match_threshold = match_threshold
        self.maximum_lost_seconds = maximum_lost_seconds
        self.class_lock_hits = class_lock_hits
        self.centroid_history_size = centroid_history_size
        self.tracker = ByteTrackTracker(
            track_thresh=self.detection_config.candidate_floor,
            match_thresh=match_threshold,
            max_lost_frames=max(1, math.ceil(maximum_lost_seconds * inference_fps)),
            camera_id=self._CAMERA_ID,
            minimum_confirmed_hits=minimum_confirmed_hits,
            class_lock_hits=class_lock_hits,
            centroid_history_size=centroid_history_size,
        )
        self.counter = MultiCameraObjectCounter()
        self._line: ObjectCountingLine | None = None
        self._sequence = 0
        self._lock = threading.Lock()
        self._inference_samples: deque[float] = deque(maxlen=240)
        self._frame_age_samples: deque[float] = deque(maxlen=240)
        self._last_payload = self._empty_payload()

    @classmethod
    def from_settings(cls, settings: EdgeSettings) -> LocalAnalyzerEngine:
        if not settings.ai_enabled:
            raise LocalAnalyzerConfigurationError(
                "Local inference is disabled. Set EDGE_AGENT_AI_ENABLED=true."
            )
        model_path = settings.openvino_model_path or settings.ai_model_path
        if model_path is None or not Path(model_path).is_file():
            raise LocalAnalyzerConfigurationError("The configured local model is unavailable.")
        if not settings.ai_model_sha256:
            raise LocalAnalyzerConfigurationError(
                "The configured local model requires an expected SHA-256."
            )
        if not settings.ai_model_name:
            raise LocalAnalyzerConfigurationError(
                "The configured local model requires a documented model name."
            )
        profile = hardware_profile(settings.hardware_profile)
        detection_config = _detection_config(settings)
        selection = select_object_detector(
            settings,
            candidate_confidence_floor=detection_config.candidate_floor,
            profile_provider_order=profile.provider_priority,
        )
        if not selection.status.available:
            raise LocalAnalyzerConfigurationError(
                selection.status.reason or "The selected detector provider is unavailable."
            )
        return cls(
            selection.detector,
            provider_status=selection.status,
            detection_config=detection_config,
            inference_fps=settings.ai_inference_fps,
            minimum_confirmed_hits=2,
            match_threshold=0.8,
            maximum_lost_seconds=max(
                settings.ai_maximum_lost_track_seconds,
                settings.ai_vehicle_maximum_lost_track_seconds,
            ),
            class_lock_hits=3,
            centroid_history_size=32,
        )

    def process_rgb(
        self,
        *,
        buffer: bytes,
        width: int,
        height: int,
        captured_at: float | None = None,
        frame_id: int | None = None,
    ) -> dict[str, object]:
        expected = width * height * 3
        if width < 1 or height < 1 or len(buffer) != expected:
            raise LocalAnalyzerInferenceError("The local frame has an invalid RGB payload.")
        with self._lock:
            self._sequence = max(self._sequence + 1, frame_id or 0)
            timestamp = captured_at or time.time()
            packet = FramePacket(
                camera_id=self._CAMERA_ID,
                captured_at=timestamp,
                sequence_number=self._sequence,
                width=width,
                height=height,
                pixel_format="rgb24",
                buffer=buffer,
            )
            try:
                result = self.detector.detect(packet)
            except Exception as exc:
                raise LocalAnalyzerInferenceError("Local detector inference failed.") from exc
            detections = filter_multiclass_detections(
                result.detections,
                self.detection_config,
            )
            tracks = self.tracker.update(detections, timestamp)
            visible = tuple(item for item in tracks if item.confirmed and not item.is_lost)
            snapshot = self.counter.update(
                camera_id=self._CAMERA_ID,
                tracks=tracks,
                config=self._counting_config(),
                timestamp=timestamp,
            )
            inference_ms = round(result.inference_duration_ms, 2)
            frame_age_ms = max(0.0, (time.time() - timestamp) * 1000.0)
            self._inference_samples.append(inference_ms)
            self._frame_age_samples.append(frame_age_ms)
            provider = self.provider_status.safe_metadata()
            self._last_payload = {
                "running": True,
                "frame_id": self._sequence,
                "visible_people": snapshot.visible_now["person"],
                "visible_vehicles": sum(
                    value for name, value in snapshot.visible_now.items() if name != "person"
                ),
                "visible_by_class": snapshot.visible_now,
                "unique_visits": snapshot.cumulative_unique_total,
                "unique_visits_by_class": snapshot.cumulative_unique,
                "entries": sum(snapshot.entered.values()),
                "exits": sum(snapshot.exited.values()),
                "entries_by_class": snapshot.entered,
                "exits_by_class": snapshot.exited,
                "line": self._line_payload(),
                "tracks": [_track_payload(item) for item in visible],
                "model": {
                    "name": self.detector.name,
                    "version": self.detector.version,
                    "score_note": (
                        "Scores are model-specific and do not guarantee real-world accuracy."
                    ),
                },
                "provider": provider,
                "tracker": self.tracker_metadata(),
                "inference_duration_ms": inference_ms,
                "average_inference_ms": round(statistics.fmean(self._inference_samples), 2),
                "p95_inference_ms": round(_percentile(self._inference_samples, 0.95), 2),
                "frame_age_ms": round(frame_age_ms, 2),
                "average_frame_age_ms": round(statistics.fmean(self._frame_age_samples), 2),
                "p95_frame_age_ms": round(_percentile(self._frame_age_samples, 0.95), 2),
                "observed_at": timestamp,
            }
            return dict(self._last_payload)

    def set_line(self, start: Point, end: Point) -> dict[str, object]:
        _validate_point(start)
        _validate_point(end)
        if math.dist(start, end) < 0.02:
            raise ValueError("The counting line is too short.")
        with self._lock:
            self._line = ObjectCountingLine(
                id="local-demo-line",
                start=start,
                end=end,
                direction_vector=(start[1] - end[1], end[0] - start[0]),
                minimum_movement=0.01,
            )
            self.counter.reset_camera(self._CAMERA_ID)
            self._last_payload = {
                **self._last_payload,
                **self._empty_counts(),
                "line": self._line_payload(),
            }
            return dict(self._last_payload)

    def reset(self, *, preserve_line: bool = False) -> dict[str, object]:
        with self._lock:
            self.tracker.reset()
            self.counter.reset_camera(self._CAMERA_ID)
            if not preserve_line:
                self._line = None
            self._sequence = 0
            self._inference_samples.clear()
            self._frame_age_samples.clear()
            self._last_payload = self._empty_payload()
            return dict(self._last_payload)

    def status(self) -> dict[str, object]:
        with self._lock:
            return dict(self._last_payload)

    def tracker_metadata(self) -> dict[str, object]:
        return {
            "name": "ByteTrack-compatible IOU tracker",
            "minimum_confirmed_hits": self.minimum_confirmed_hits,
            "match_threshold": self.match_threshold,
            "lost_track_timeout_seconds": self.maximum_lost_seconds,
            "class_lock_hits": self.class_lock_hits,
            "maximum_track_age_frames": self.tracker.max_lost_frames,
            "centroid_history_size": self.centroid_history_size,
        }

    def _counting_config(self) -> MultiClassCountingConfig:
        return MultiClassCountingConfig(
            enabled=True,
            modes=() if self._line is None else ("line_crossing",),
            classes=OBJECT_CLASSES,
            lines=() if self._line is None else (self._line,),
            lost_track_timeout_seconds=self.maximum_lost_seconds,
        )

    def _line_payload(self) -> dict[str, object] | None:
        if self._line is None:
            return None
        return {
            "start": {"x": self._line.start[0], "y": self._line.start[1]},
            "end": {"x": self._line.end[0], "y": self._line.end[1]},
        }

    def _empty_counts(self) -> dict[str, object]:
        zeros = {item: 0 for item in OBJECT_CLASSES}
        return {
            "visible_people": 0,
            "visible_vehicles": 0,
            "visible_by_class": dict(zeros),
            "unique_visits": 0,
            "unique_visits_by_class": dict(zeros),
            "entries": 0,
            "exits": 0,
            "entries_by_class": dict(zeros),
            "exits_by_class": dict(zeros),
        }

    def _empty_payload(self) -> dict[str, object]:
        return {
            "running": False,
            "frame_id": None,
            **self._empty_counts(),
            "line": self._line_payload(),
            "tracks": [],
            "model": {
                "name": self.detector.name,
                "version": self.detector.version,
                "score_note": "Scores are model-specific and require real-world evaluation.",
            },
            "provider": self.provider_status.safe_metadata(),
            "tracker": self.tracker_metadata(),
            "inference_duration_ms": None,
            "average_inference_ms": None,
            "p95_inference_ms": None,
            "frame_age_ms": None,
            "average_frame_age_ms": None,
            "p95_frame_age_ms": None,
            "observed_at": None,
        }


def _detection_config(settings: EdgeSettings) -> MultiClassDetectionConfig:
    thresholds = dict(DEFAULT_CONFIDENCE_THRESHOLDS)
    thresholds["person"] = settings.ai_confidence_threshold
    vehicle_classes: tuple[ObjectClass, ...] = (
        "car",
        "bus",
        "van",
        "truck",
        "motorcycle",
        "bicycle",
    )
    for object_class in vehicle_classes:
        thresholds[object_class] = settings.ai_vehicle_confidence_threshold
    minimum_areas = dict(DEFAULT_MINIMUM_AREAS)
    minimum_areas["person"] = settings.ai_min_person_area
    for object_class in vehicle_classes:
        minimum_areas[object_class] = settings.ai_min_vehicle_area
    return MultiClassDetectionConfig(
        confidence_thresholds=thresholds,
        minimum_areas=minimum_areas,
        minimum_width=min(settings.ai_min_person_width, settings.ai_min_vehicle_width),
        minimum_height=min(settings.ai_min_person_height, settings.ai_min_vehicle_height),
    )


def _fallback_provider_status(detector: DetectorLike) -> DetectorProviderStatus:
    status = getattr(detector, "provider_status", None)
    if isinstance(status, DetectorProviderStatus):
        return status
    return DetectorProviderStatus(
        configured_provider="test",
        active_provider="test",
        available=True,
        fallback_used=False,
        reason=None,
        model_name=detector.name,
        model_version=detector.version,
        runtime_label="Test detector",
    )


def _track_payload(track: TrackedObjectState) -> dict[str, object]:
    box = track.bounding_box
    prefix = "P" if track.class_name == "person" else "V"
    return {
        "track_id": f"{prefix}-{track.track_id}",
        "class_name": track.class_name,
        "original_model_class": track.original_model_class,
        "confidence": round(track.confidence, 4),
        "box": {"x1": box.x1, "y1": box.y1, "x2": box.x2, "y2": box.y2},
    }


def _percentile(values: deque[float], fraction: float) -> float:
    ordered = sorted(values)
    if not ordered:
        return 0.0
    index = max(0, min(len(ordered) - 1, math.ceil(len(ordered) * fraction) - 1))
    return ordered[index]


def _validate_point(point: Point) -> None:
    if len(point) != 2 or any(not math.isfinite(value) for value in point):
        raise ValueError("Counting-line coordinates are invalid.")
    if any(value < 0.0 or value > 1.0 for value in point):
        raise ValueError("Counting-line coordinates must be normalized between 0 and 1.")
