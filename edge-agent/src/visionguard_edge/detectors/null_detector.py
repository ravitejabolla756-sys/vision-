"""
No-op implementations of interfaces for computer vision.
"""

from __future__ import annotations

import uuid
from typing import Any

from visionguard_edge.detection.contracts import (
    ActionClassifier,
    Detection,
    DetectorProviderStatus,
    FramePacket,
    InferenceResult,
    ObjectDetector,
    PoseDetector,
)


class NullObjectDetector(ObjectDetector):
    """No-op object detector returning zero detections."""

    def __init__(
        self,
        *,
        configured_provider: str = "unavailable",
        reason: str = "detector_disabled",
    ) -> None:
        self._configured_provider = configured_provider
        self._reason = reason

    @property
    def name(self) -> str:
        return "null_detector"

    @property
    def version(self) -> str:
        return "0.0.0"

    @property
    def provider_name(self) -> str:
        return "unavailable"

    @property
    def provider_status(self) -> DetectorProviderStatus:
        return DetectorProviderStatus(
            configured_provider=self._configured_provider,
            active_provider=self.provider_name,
            available=False,
            fallback_used=False,
            reason=self._reason,
            model_name=self.name,
            model_version=self.version,
        )

    def detect(self, packet: FramePacket) -> InferenceResult:
        return InferenceResult(
            camera_id=packet.camera_id,
            frame_timestamp=packet.captured_at,
            model_name=self.name,
            model_version=self.version,
            inference_duration_ms=0.0,
            detections=(),
            provider_name=self.provider_name,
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
