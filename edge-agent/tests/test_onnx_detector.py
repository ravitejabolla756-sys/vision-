"""
Tests for ONNX Runtime adapter and ONNX Object Detector.
"""

from __future__ import annotations

import uuid
from pathlib import Path
from unittest.mock import MagicMock

import numpy as np
import pytest

from visionguard_edge.detection.contracts import (
    DetectorNotAvailableError,
    FramePacket,
    ModelDescriptor,
)
from visionguard_edge.detection.onnx_runtime import OnnxInferenceRuntime
from visionguard_edge.detectors.onnx_person import OnnxObjectDetector


def test_onnx_runtime_initialization_missing_model() -> None:
    desc = ModelDescriptor(
        model_name="missing", model_version="1.0.0", model_path="nonexistent.onnx"
    )
    runtime = OnnxInferenceRuntime()
    with pytest.raises(DetectorNotAvailableError, match="Model file not found"):
        runtime.initialize(desc)


def test_onnx_runtime_initialization_invalid_extension() -> None:
    # Create temp file with wrong extension
    tmp_file = Path("test_temp.txt")
    tmp_file.touch()
    try:
        desc = ModelDescriptor(
            model_name="wrong_ext", model_version="1.0.0", model_path=str(tmp_file)
        )
        runtime = OnnxInferenceRuntime()
        with pytest.raises(DetectorNotAvailableError, match="not a valid .onnx file"):
            runtime.initialize(desc)
    finally:
        tmp_file.unlink()


def test_onnx_runtime_initialization_oversized_model() -> None:
    # Create an oversized temp file (> 500MB)
    tmp_file = Path("oversized.onnx")
    with open(tmp_file, "wb") as f:
        f.seek(501 * 1024 * 1024)
        f.write(b"\x00")
    try:
        desc = ModelDescriptor(
            model_name="oversized", model_version="1.0.0", model_path=str(tmp_file)
        )
        runtime = OnnxInferenceRuntime()
        with pytest.raises(DetectorNotAvailableError, match="Model file exceeds secure size"):
            runtime.initialize(desc)
    finally:
        tmp_file.unlink()


def test_onnx_runtime_checksum_validation(tmp_path: Path) -> None:
    model_file = tmp_path / "model.onnx"
    model_file.write_bytes(b"dummy onnx content")

    desc = ModelDescriptor(
        model_name="checksum_fail",
        model_version="1.0.0",
        model_path=str(model_file),
        expected_sha256="wronghash123",
    )
    runtime = OnnxInferenceRuntime()
    with pytest.raises(DetectorNotAvailableError, match="Model SHA-256 verification failed"):
        runtime.initialize(desc)


def test_onnx_detector_detect_before_load(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # Mock ort.InferenceSession initialization to avoid needing a real ONNX file
    mock_session = MagicMock()
    mock_input = MagicMock()
    mock_input.name = "images"
    mock_input.shape = [1, 3, 640, 640]
    mock_session.get_inputs.return_value = [mock_input]
    # YOLO output shape (1, 5, 100) -> 1 box of person class with 0.9 confidence
    # output structure: [cx, cy, w, h, class_score]
    # YOLO output shape (1, 5, 10) -> 10 boxes, each with cx, cy, w, h, class_score
    dummy_out = np.zeros((1, 5, 10), dtype=np.float32)
    dummy_out[0, 0, 0] = 320.0  # cx
    dummy_out[0, 1, 0] = 320.0  # cy
    dummy_out[0, 2, 0] = 100.0  # w
    dummy_out[0, 3, 0] = 100.0  # h
    dummy_out[0, 4, 0] = 0.9  # person score
    mock_session.run.return_value = [dummy_out]

    monkeypatch.setattr("onnxruntime.InferenceSession", lambda *args, **kwargs: mock_session)

    model_file = tmp_path / "model.onnx"
    model_file.write_bytes(b"dummy onnx content")

    desc = ModelDescriptor(
        model_name="yolo",
        model_version="1.0.0",
        model_path=str(model_file),
        input_width=640,
        input_height=640,
    )

    detector = OnnxObjectDetector(desc, confidence_threshold=0.5, nms_threshold=0.5)

    # Calling detect triggers dynamic load
    packet = FramePacket(
        camera_id=uuid.uuid4(),
        captured_at=1000.0,
        sequence_number=1,
        width=640,
        height=480,
        pixel_format="rgb24",
        buffer=b"\x00" * (640 * 480 * 3),
    )

    result = detector.detect(packet)
    assert detector.is_loaded() is True
    assert result.model_name == "yolo"
    assert len(result.detections) == 1
    assert result.detections[0].class_name == "person"
    assert result.detections[0].original_model_class == "person"
    assert result.detections[0].camera_id == packet.camera_id
    assert result.detections[0].frame_timestamp == packet.captured_at
    assert result.detections[0].source_frame_width == 640
    assert result.detections[0].source_frame_height == 480
    assert result.detections[0].centroid is not None
    assert pytest.approx(result.detections[0].confidence) == 0.9

    # Check normalized coordinate mapping
    box = result.detections[0].bounding_box
    # original cx=320, cy=320, w=100, h=100 inside 640x640 letterbox
    # (src_h 480 padded with 80 top/bottom)
    # y corner raw in letterbox: cy - h/2 = 320 - 50 = 270.
    # Pad top = 80. y in src = (270 - 80) = 190.
    # normalized y1 = 190 / 480 = 0.3958
    assert pytest.approx(box.y1, abs=1e-3) == 190.0 / 480.0


def test_cuda_provider_receives_explicit_memory_limit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    captured: dict[str, object] = {}

    class FakeSession:
        def __init__(self, _path: str, *, providers: list[object]) -> None:
            captured["providers"] = providers

    model = tmp_path / "cuda.onnx"
    model.write_bytes(b"model")
    monkeypatch.setattr(
        "visionguard_edge.detection.onnx_runtime.ort.get_available_providers",
        lambda: ["CUDAExecutionProvider", "CPUExecutionProvider"],
    )
    monkeypatch.setattr("visionguard_edge.detection.onnx_runtime.ort.InferenceSession", FakeSession)
    runtime = OnnxInferenceRuntime(
        provider_order=("CUDAExecutionProvider", "CPUExecutionProvider"),
        gpu_memory_limit_bytes=512 * 1024 * 1024,
    )
    runtime.initialize(
        ModelDescriptor(
            model_name="cuda",
            model_version="1",
            model_path=str(model),
        )
    )

    assert captured["providers"] == [
        (
            "CUDAExecutionProvider",
            {
                "gpu_mem_limit": str(512 * 1024 * 1024),
                "arena_extend_strategy": "kSameAsRequested",
            },
        ),
        "CPUExecutionProvider",
    ]
