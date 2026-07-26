"""
Tests for Phase 10A computer vision data contracts.
"""

from __future__ import annotations

import uuid

import pytest

from visionguard_edge.detection.contracts import (
    BoundingBox,
    Detection,
    FramePacket,
    InferenceResult,
    ModelDescriptor,
    ModelRegistry,
)
from visionguard_edge.rtsp import LocalFrame


def test_frame_packet_creation() -> None:
    camera_id = uuid.uuid4()
    packet = FramePacket(
        camera_id=camera_id,
        captured_at=1627250000.0,
        sequence_number=42,
        width=1920,
        height=1080,
        pixel_format="rgb24",
        buffer=b"\x00" * 10,
    )
    assert packet.camera_id == camera_id
    assert packet.captured_at == 1627250000.0
    assert packet.sequence_number == 42
    assert packet.width == 1920
    assert packet.height == 1080
    assert packet.pixel_format == "rgb24"
    assert packet.buffer == b"\x00" * 10


def test_frame_packet_from_local_frame() -> None:
    camera_id = uuid.uuid4()
    lf = LocalFrame(
        camera_id=camera_id,
        sequence=5,
        captured_monotonic=12.34,
        captured_utc=1627250000.0,
        width=640,
        height=480,
        pixel_format="rgb24",
        buffer=b"\xff" * 20,
    )
    packet = FramePacket.from_local_frame(lf)
    assert packet.camera_id == camera_id
    assert packet.sequence_number == 5
    assert packet.captured_at == 1627250000.0
    assert packet.width == 640
    assert packet.height == 480
    assert packet.buffer == b"\xff" * 20


def test_bounding_box_validation() -> None:
    # Valid box
    box = BoundingBox(x1=0.1, y1=0.2, x2=0.8, y2=0.9, is_normalized=True)
    assert box.x1 == 0.1
    assert box.y2 == 0.9

    # Invalid coordinates x1 > x2
    with pytest.raises(ValueError, match="x1.*cannot be greater than x2"):
        BoundingBox(x1=0.8, y1=0.2, x2=0.1, y2=0.9, is_normalized=True)

    # Invalid coordinates y1 > y2
    with pytest.raises(ValueError, match="y1.*cannot be greater than y2"):
        BoundingBox(x1=0.1, y1=0.9, x2=0.8, y2=0.2, is_normalized=True)

    # Pixel coordinates should bypass validation constraints
    # (which only apply to is_normalized=True)
    pixel_box = BoundingBox(x1=100.0, y1=200.0, x2=50.0, y2=150.0, is_normalized=False)
    assert pixel_box.x1 == 100.0
    assert pixel_box.x2 == 50.0


def test_detection_creation() -> None:
    box = BoundingBox(x1=0.1, y1=0.2, x2=0.8, y2=0.9)
    det = Detection(
        class_id=0,
        class_name="person",
        confidence=0.95,
        bounding_box=box,
        track_id=1,
        attributes={"gender": "male"},
    )
    assert det.class_id == 0
    assert det.class_name == "person"
    assert det.confidence == 0.95
    assert det.bounding_box == box
    assert det.track_id == 1
    assert det.attributes == {"gender": "male"}


def test_inference_result_creation() -> None:
    camera_id = uuid.uuid4()
    box = BoundingBox(x1=0.1, y1=0.2, x2=0.8, y2=0.9)
    det = Detection(class_id=0, class_name="person", confidence=0.95, bounding_box=box)
    res = InferenceResult(
        camera_id=camera_id,
        frame_timestamp=1627250000.0,
        model_name="yolov8n",
        model_version="1.0.0",
        inference_duration_ms=45.2,
        detections=(det,),
        warnings=("low illumination",),
    )
    assert res.camera_id == camera_id
    assert res.frame_timestamp == 1627250000.0
    assert res.model_name == "yolov8n"
    assert res.model_version == "1.0.0"
    assert res.inference_duration_ms == 45.2
    assert res.detections == (det,)
    assert res.warnings == ("low illumination",)


def test_model_registry() -> None:
    registry = ModelRegistry()
    desc = ModelDescriptor(
        model_name="yolov8n",
        model_version="1.0.0",
        model_path="models/yolov8n.onnx",
        expected_sha256="abcdef",
        input_width=640,
        input_height=640,
    )
    registry.register(desc)
    assert registry.get("yolov8n") == desc
    assert registry.get("nonexistent") is None
