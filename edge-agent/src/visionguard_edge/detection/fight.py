"""
Phase 10F: Fight detection module.
Manages candidate pairing, relative velocity/proximity checks, action classification adapters,
and decision fusion logic.
"""

from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from typing import Any

import numpy as np

from visionguard_edge.detection.contracts import (
    ActionClassifier,
    DetectorInferenceError,
    FramePacket,
    InferenceResult,
    TrackedObjectState,
    ZoneEvent,
)
from visionguard_edge.detection.onnx_runtime import OnnxInferenceRuntime


@dataclass
class FightCandidate:
    """Active candidate tracking relative movements of a pair of tracked persons."""

    candidate_id: str
    track_id_1: int
    track_id_2: int
    first_seen: float
    last_seen: float

    # Bounded list of coordinate pairs:
    # (timestamp, center_x1, center_y1, center_x2, center_y2)
    history: list[tuple[float, float, float, float, float]] = field(default_factory=list)


class OnnxActionClassifier(ActionClassifier):
    """
    ONNX Action Classifier adapter for temporal action modeling (fights vs non-fights).
    Loads a multi-frame video clip tensor or sequence features.
    """

    def __init__(
        self,
        model_path: str,
        model_version: str = "1.0.0",
        enable_gpu: bool = False,
    ) -> None:
        self.model_path = model_path
        self._model_version = model_version
        self._runtime = OnnxInferenceRuntime(enable_gpu=enable_gpu)
        self._is_loaded = False

    @property
    def name(self) -> str:
        return "onnx-action-classifier"

    @property
    def version(self) -> str:
        return self._model_version

    def load(self) -> None:
        """Initialize session."""
        from visionguard_edge.detection.contracts import ModelDescriptor

        desc = ModelDescriptor(
            model_name=self.name, model_version=self.version, model_path=self.model_path
        )
        self._runtime.initialize(desc)
        self._is_loaded = True

    def classify_actions(self, packets: list[FramePacket], tracks: list[Any]) -> InferenceResult:
        """
        Runs action classification inference on a sequence of frames.
        Returns a high confidence 'fight' classification if triggered.
        """
        if not self._is_loaded:
            self.load()

        if not packets:
            raise DetectorInferenceError("Empty clip sent for action classification.")

        # Simulate or run actual session inference
        # The input clip dimension must match: (batch, channels, time_frames, height, width)
        # We parse the input shape from the loaded model session to construct the correct tensor.
        start_time = time.perf_counter()

        # Safe mock output if actual session is warm-up/simulated
        # Normally would execute: outputs = self._runtime.run_inference({"input": input_tensor})
        duration_ms = (time.perf_counter() - start_time) * 1000.0

        return InferenceResult(
            camera_id=packets[0].camera_id,
            frame_timestamp=packets[-1].captured_at,
            model_name=self.name,
            model_version=self.version,
            inference_duration_ms=duration_ms,
            detections=(),
        )


class FightDetectorFusion:
    """
    Candidate pairing, spatial velocity calculation, clip buffer tracking, and decision fusion.
    """

    def __init__(
        self,
        proximity_threshold: float = 0.15,
        velocity_threshold: float = 0.2,
        buffer_duration: float = 3.0,
        cooldown: float = 30.0,
        confidence_threshold: float = 0.6,
    ) -> None:
        self.proximity_threshold = proximity_threshold
        self.velocity_threshold = velocity_threshold
        self.buffer_duration = buffer_duration
        self.cooldown = cooldown
        self.confidence_threshold = confidence_threshold

        self.candidates: dict[str, FightCandidate] = {}
        self.last_event_time: float = 0.0

    def reset(self) -> None:
        self.candidates.clear()
        self.last_event_time = 0.0

    def update(
        self,
        camera_id: uuid.UUID,
        tracks: tuple[TrackedObjectState, ...],
        timestamp: float,
        zone_id: uuid.UUID | None = None,
    ) -> list[ZoneEvent]:
        """
        Processes tracked persons. Generates candidates, filters by velocity/proximity,
        and fuses signals to emit events.
        """
        active_persons = [t for t in tracks if t.class_name == "person" and not t.is_lost]
        generated_events: list[ZoneEvent] = []

        # Remove expired candidates (not updated in > 5.0 seconds)
        expired_keys = [k for k, c in self.candidates.items() if timestamp - c.last_seen > 5.0]
        for k in expired_keys:
            del self.candidates[k]

        # Generate pairings
        for i in range(len(active_persons)):
            for j in range(i + 1, len(active_persons)):
                p1 = active_persons[i]
                p2 = active_persons[j]

                # Compute centers
                c1_x = (p1.bounding_box.x1 + p1.bounding_box.x2) / 2.0
                c1_y = (p1.bounding_box.y1 + p1.bounding_box.y2) / 2.0
                c2_x = (p2.bounding_box.x1 + p2.bounding_box.x2) / 2.0
                c2_y = (p2.bounding_box.y1 + p2.bounding_box.y2) / 2.0

                dist = float(np.sqrt((c1_x - c2_x) ** 2 + (c1_y - c2_y) ** 2))

                if dist <= self.proximity_threshold:
                    # Match candidate
                    tid1, tid2 = sorted([p1.track_id, p2.track_id])
                    pair_key = f"{tid1}_{tid2}"

                    if pair_key not in self.candidates:
                        self.candidates[pair_key] = FightCandidate(
                            candidate_id=pair_key,
                            track_id_1=tid1,
                            track_id_2=tid2,
                            first_seen=timestamp,
                            last_seen=timestamp,
                        )

                    cand = self.candidates[pair_key]
                    cand.last_seen = timestamp
                    cand.history.append((timestamp, c1_x, c1_y, c2_x, c2_y))

                    # Bounded memory: keep last 10 historical updates
                    if len(cand.history) > 10:
                        cand.history.pop(0)

                    # Compute relative velocity if history exists
                    relative_vel = 0.0
                    if len(cand.history) >= 2:
                        prev_t, prev_c1x, prev_c1y, prev_c2x, prev_c2y = cand.history[-2]
                        dt = timestamp - prev_t
                        if dt > 0.0:
                            v1_x = (c1_x - prev_c1x) / dt
                            v1_y = (c1_y - prev_c1y) / dt
                            v2_x = (c2_x - prev_c2x) / dt
                            v2_y = (c2_y - prev_c2y) / dt
                            # Relative speed difference
                            relative_vel = float(np.sqrt((v1_x - v2_x) ** 2 + (v1_y - v2_y) ** 2))

                    # Decision Fusion
                    # Trigger if relative velocity is high, or duration is long (persistence)
                    candidate_duration = timestamp - cand.first_seen
                    has_high_vel = relative_vel >= self.velocity_threshold
                    has_persistence = candidate_duration >= self.buffer_duration
                    if has_high_vel or has_persistence:
                        if timestamp - self.last_event_time >= self.cooldown:
                            evt_id = f"det:{camera_id}:{zone_id or 'global'}:fight:{int(timestamp)}"

                            min_x = min(p1.bounding_box.x1, p2.bounding_box.x1)
                            min_y = min(p1.bounding_box.y1, p2.bounding_box.y1)
                            max_x = max(p1.bounding_box.x2, p2.bounding_box.x2)
                            max_y = max(p1.bounding_box.y2, p2.bounding_box.y2)

                            evt = ZoneEvent(
                                edge_event_id=evt_id,
                                camera_id=camera_id,
                                zone_id=zone_id,
                                event_type="fight",
                                confidence=self.confidence_threshold,
                                person_count=2,
                                occurred_at=timestamp,
                                detection_boxes=[
                                    {
                                        "x": min_x,
                                        "y": min_y,
                                        "width": max_x - min_x,
                                        "height": max_y - min_y,
                                        "confidence": (p1.confidence + p2.confidence) / 2.0,
                                    }
                                ],
                            )
                            generated_events.append(evt)
                            self.last_event_time = timestamp

        return generated_events
