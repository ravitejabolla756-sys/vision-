"""
Tests for Null implementations of computer vision interfaces.
"""

from __future__ import annotations

import uuid

from visionguard_edge.detection.contracts import FramePacket
from visionguard_edge.detectors.null_detector import (
    NullActionClassifier,
    NullObjectDetector,
    NullPoseDetector,
)


def test_null_detectors() -> None:
    camera_id = uuid.uuid4()
    packet = FramePacket(
        camera_id=camera_id,
        captured_at=100.0,
        sequence_number=1,
        width=640,
        height=480,
        pixel_format="rgb24",
        buffer=b"\x00",
    )

    # Null Object Detector
    od = NullObjectDetector()
    res_od = od.detect(packet)
    assert res_od.model_name == "null_detector"
    assert len(res_od.detections) == 0

    # Null Pose Detector
    pd = NullPoseDetector()
    res_pd = pd.estimate_pose(packet, detections=())
    assert res_pd.model_name == "null_pose"

    # Null Action Classifier
    ac = NullActionClassifier()
    res_ac = ac.classify_actions([packet], tracks=[])
    assert res_ac.model_name == "null_action"
