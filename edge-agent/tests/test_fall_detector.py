"""
Unit tests for FallDetector pose adapter and FallStateMachine.
"""

from __future__ import annotations

import uuid
from pathlib import Path
from unittest.mock import MagicMock

import numpy as np
import pytest

from visionguard_edge.detection.contracts import (
    BoundingBox,
    Detection,
    FramePacket,
    ModelDescriptor,
    TrackedObjectState,
)
from visionguard_edge.detection.fall_state import FallStateMachine
from visionguard_edge.detectors.onnx_pose import OnnxPoseDetector


def test_fall_state_machine_standing_person() -> None:
    fsm = FallStateMachine(fall_velocity_threshold=0.1, aspect_ratio_threshold=1.2)

    # Standing person box: height = 0.6, width = 0.2, ratio = 0.33
    t1 = TrackedObjectState(
        track_id=1,
        bounding_box=BoundingBox(0.1, 0.1, 0.3, 0.7),
        confidence=0.9,
        class_id=0,
        class_name="person",
        is_lost=False,
        first_seen=1000.0,
        last_seen=1000.0,
    )

    state1 = fsm.update_track(t1, 1000.0)
    assert state1 == "normal"

    # Still standing
    state2 = fsm.update_track(t1, 1001.0)
    assert state2 == "normal"


def test_fall_state_machine_fall_sequence() -> None:
    # Set persistence_duration_seconds to 1.0s for testing
    fsm = FallStateMachine(
        fall_velocity_threshold=0.1, aspect_ratio_threshold=1.2, persistence_duration_seconds=1.0
    )

    # Frame 0: Standing person
    t0 = TrackedObjectState(
        track_id=1,
        bounding_box=BoundingBox(0.1, 0.1, 0.3, 0.7),  # h = 0.6
        confidence=0.9,
        class_id=0,
        class_name="person",
        is_lost=False,
        first_seen=1000.0,
        last_seen=1000.0,
    )
    assert fsm.update_track(t0, 1000.0) == "normal"

    # Frame 1: Rapid drop in vertical height (velocity check) -> possible_fall
    t1 = TrackedObjectState(
        track_id=1,
        bounding_box=BoundingBox(0.1, 0.4, 0.5, 0.7),  # h = 0.3 (dropped by 0.3 over 0.5s)
        confidence=0.9,
        class_id=0,
        class_name="person",
        is_lost=False,
        first_seen=1000.0,
        last_seen=1000.5,
    )
    assert fsm.update_track(t1, 1000.5) == "possible_fall"

    # Frame 2: Person remains down (width/height ratio = 0.4/0.3 = 1.33 > 1.2) -> falling
    assert fsm.update_track(t1, 1001.0) == "falling"

    # Frame 3: Staying down past persistence_duration_seconds (1.0s) -> down
    # 1002.5 - 1001.0 (first seen down) = 1.5s > 1.0s
    assert fsm.update_track(t1, 1002.5) == "down"

    # Frame 4: Recovery back to standing
    t4 = TrackedObjectState(
        track_id=1,
        bounding_box=BoundingBox(0.1, 0.1, 0.3, 0.7),  # h = 0.6
        confidence=0.9,
        class_id=0,
        class_name="person",
        is_lost=False,
        first_seen=1000.0,
        last_seen=1003.0,
    )
    assert fsm.update_track(t4, 1003.0) == "normal"


def test_onnx_pose_detector_mock(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    mock_session = MagicMock()
    mock_input = MagicMock()
    mock_input.name = "images"
    mock_input.shape = [1, 3, 640, 640]
    mock_session.get_inputs.return_value = [mock_input]

    # YOLO-pose output shape (1, 56, 1) -> 1 box, 17 keypoints
    # output structure: [cx, cy, w, h, conf, kps...]
    dummy_out = np.zeros((1, 56, 10), dtype=np.float32)
    dummy_out[0, 0, 0] = 320.0  # cx
    dummy_out[0, 1, 0] = 320.0  # cy
    dummy_out[0, 2, 0] = 100.0  # w
    dummy_out[0, 3, 0] = 100.0  # h
    dummy_out[0, 4, 0] = 0.9  # conf
    # Set left shoulder and hip to test horizontal layout (dy < dx angle test)
    # Shoulder index 5 (x, y, conf) -> indexes: 5+15=20, 21, 22
    dummy_out[0, 20, 0] = 300.0  # sh_x
    dummy_out[0, 21, 0] = 300.0  # sh_y
    dummy_out[0, 22, 0] = 0.95  # conf
    # Hip index 11 (x, y, conf) -> indexes: 5+33=38, 39, 40
    dummy_out[0, 38, 0] = 400.0  # hip_x
    dummy_out[0, 39, 0] = 310.0  # hip_y
    dummy_out[0, 40, 0] = 0.95  # conf

    mock_session.run.return_value = [dummy_out]
    monkeypatch.setattr("onnxruntime.InferenceSession", lambda *args, **kwargs: mock_session)

    model_file = tmp_path / "pose.onnx"
    model_file.write_bytes(b"dummy onnx content")

    desc = ModelDescriptor(
        model_name="yolov8n-pose", model_version="1.0.0", model_path=str(model_file)
    )

    detector = OnnxPoseDetector(desc)
    packet = FramePacket(
        camera_id=uuid.uuid4(),
        captured_at=1000.0,
        sequence_number=1,
        width=640,
        height=480,
        pixel_format="rgb24",
        buffer=b"\x00" * (640 * 480 * 3),
    )

    prior = Detection(
        class_id=0,
        class_name="person",
        confidence=0.9,
        bounding_box=BoundingBox(0.421875, 0.395833, 0.578125, 0.604167),
    )

    result = detector.estimate_pose(packet, (prior,))
    assert len(result.detections) == 1
    assert result.detections[0].keypoints is not None
    assert len(result.detections[0].keypoints) == 17
