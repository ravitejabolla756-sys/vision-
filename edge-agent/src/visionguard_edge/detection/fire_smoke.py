"""
Phase 10E: Fire and Smoke detection module.
Evaluates multi-frame persistence, spatial overlap, and emits safe event structures.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field

from visionguard_edge.detection.contracts import Detection, ZoneEvent


@dataclass
class FireSmokeState:
    """Historical verification state for fire or smoke detections."""

    class_name: str
    persistence_frames: int
    cooldown_seconds: float
    history: list[list[Detection]] = field(default_factory=list)
    last_event_time: float = 0.0


class FireSmokeDetectorVerifier:
    """
    Evaluates fire and smoke events across frames.
    Avoids false positives from isolated detections.
    """

    def __init__(
        self,
        fire_persistence: int = 3,
        smoke_persistence: int = 5,
        fire_cooldown: float = 30.0,
        smoke_cooldown: float = 60.0,
    ) -> None:
        self.states = {
            "fire": FireSmokeState("fire", fire_persistence, fire_cooldown),
            "smoke": FireSmokeState("smoke", smoke_persistence, smoke_cooldown),
        }

    def reset(self) -> None:
        for state in self.states.values():
            state.history.clear()
            state.last_event_time = 0.0

    def process_frame(
        self,
        camera_id: uuid.UUID,
        detections: tuple[Detection, ...],
        timestamp: float,
        zone_id: uuid.UUID | None = None,
    ) -> list[ZoneEvent]:
        """
        Processes a new frame of detections.
        Returns a list of verified critical ZoneEvents.
        """
        generated_events: list[ZoneEvent] = []

        # Split current detections by class
        current_by_class: dict[str, list[Detection]] = {"fire": [], "smoke": []}
        for det in detections:
            if det.class_name in ("fire", "smoke"):
                current_by_class[det.class_name].append(det)

        for label in ("fire", "smoke"):
            state = self.states[label]
            curr_dets = current_by_class[label]

            # Add to history
            state.history.append(curr_dets)
            if len(state.history) > state.persistence_frames:
                state.history.pop(0)

            # Check persistence: must have detections in the last N consecutive frames
            if len(state.history) < state.persistence_frames:
                continue

            all_consecutive = True
            for frame_dets in state.history:
                if not frame_dets:
                    all_consecutive = False
                    break

            if all_consecutive:
                # Spatial overlap check: verify bounding box intersection across frames
                # Validate that the most recent detection overlaps with previous frame's dets
                spatial_overlap = True
                if len(state.history) >= 2:
                    last_frame = state.history[-1]
                    prev_frame = state.history[-2]

                    matched = False
                    for d_last in last_frame:
                        b_last = d_last.bounding_box
                        coords_last = (b_last.x1, b_last.y1, b_last.x2, b_last.y2)
                        for d_prev in prev_frame:
                            b_prev = d_prev.bounding_box
                            coords_prev = (b_prev.x1, b_prev.y1, b_prev.x2, b_prev.y2)
                            if self._compute_iou(coords_last, coords_prev) > 0.1:
                                matched = True
                                break
                        if matched:
                            break
                    if not matched:
                        spatial_overlap = False

                if spatial_overlap:
                    # Enforce cooldown check
                    if timestamp - state.last_event_time >= state.cooldown_seconds:
                        # Event aggregation
                        confidences = [
                            d.confidence for frame_dets in state.history for d in frame_dets
                        ]
                        avg_conf = sum(confidences) / len(confidences) if confidences else 0.0

                        # Use the most recent box as anchor coordinates
                        recent_boxes = []
                        if state.history[-1]:
                            d = state.history[-1][0]
                            recent_boxes.append(
                                {
                                    "x": d.bounding_box.x1,
                                    "y": d.bounding_box.y1,
                                    "width": d.bounding_box.x2 - d.bounding_box.x1,
                                    "height": d.bounding_box.y2 - d.bounding_box.y1,
                                    "confidence": d.confidence,
                                }
                            )

                        evt_id = f"det:{camera_id}:{zone_id or 'global'}:{label}:{int(timestamp)}"
                        evt = ZoneEvent(
                            edge_event_id=evt_id,
                            camera_id=camera_id,
                            zone_id=zone_id,
                            event_type=label,  # fire or smoke
                            confidence=float(avg_conf),
                            person_count=None,
                            occurred_at=timestamp,
                            detection_boxes=recent_boxes,
                        )
                        generated_events.append(evt)
                        state.last_event_time = timestamp

        return generated_events

    def _compute_iou(
        self, box1: tuple[float, float, float, float], box2: tuple[float, float, float, float]
    ) -> float:
        x1 = max(box1[0], box2[0])
        y1 = max(box1[1], box2[1])
        x2 = min(box1[2], box2[2])
        y2 = min(box1[3], box2[3])

        intersection = max(0.0, x2 - x1) * max(0.0, y2 - y1)
        area1 = (box1[2] - box1[0]) * (box1[3] - box1[1])
        area2 = (box2[2] - box2[0]) * (box2[3] - box2[1])
        union = area1 + area2 - intersection

        if union <= 0.0:
            return 0.0
        return intersection / union
