"""
No-op implementations of interfaces for computer vision.
"""

from __future__ import annotations

import uuid
from typing import Any

from visionguard_edge.detection.contracts import (
    ActionClassifier,
    Detection,
    FramePacket,
    InferenceResult,
    ObjectDetector,
    PoseDetector,
)


class NullObjectDetector(ObjectDetector):
    """No-op object detector returning zero detections."""

    @property
    def name(self) -> str:
        return "null_detector"

    @property
    def version(self) -> str:
        return "0.0.0"

    def detect(self, packet: FramePacket) -> InferenceResult:
        return InferenceResult(
            camera_id=packet.camera_id,
            frame_timestamp=packet.captured_at,
            model_name=self.name,
            model_version=self.version,
            inference_duration_ms=0.0,
            detections=(),
        )


class NullPoseDetector(PoseDetector):
    """No-op pose detector returning zero detections/poses."""

    @property
    def name(self) -> str:
        return "null_pose"

    @property
    def version(self) -> str:
        return "0.0.0"

    def estimate_pose(
        self, packet: FramePacket, detections: tuple[Detection, ...]
    ) -> InferenceResult:
        return InferenceResult(
            camera_id=packet.camera_id,
            frame_timestamp=packet.captured_at,
            model_name=self.name,
            model_version=self.version,
            inference_duration_ms=0.0,
            detections=detections,
        )


class NullActionClassifier(ActionClassifier):
    """No-op action classifier returning empty classification results."""

    @property
    def name(self) -> str:
        return "null_action"

    @property
    def version(self) -> str:
        return "0.0.0"

    def classify_actions(self, packets: list[FramePacket], tracks: list[Any]) -> InferenceResult:
        camera_id = packets[0].camera_id if packets else uuid.uuid4()
        timestamp = packets[0].captured_at if packets else 0.0
        return InferenceResult(
            camera_id=camera_id,
            frame_timestamp=timestamp,
            model_name=self.name,
            model_version=self.version,
            inference_duration_ms=0.0,
            detections=(),
        )
