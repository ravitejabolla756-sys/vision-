from __future__ import annotations

import os
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from visionguard_edge.config import EdgeSettings
from visionguard_edge.detection.contracts import (
    DetectorNotAvailableError,
    DetectorProviderStatus,
    FramePacket,
)
from visionguard_edge.detectors import factory as detector_factory
from visionguard_edge.detectors.openvino import IntelOpenVinoDetector
from visionguard_edge.openvino_capabilities import detect_openvino_capabilities


class FakeOpenVinoDetector:
    failing_devices: set[str] = set()

    def __init__(self, descriptor: Any, *, device: str, **_kwargs: Any) -> None:
        self.descriptor = descriptor
        self.device = device
        self.loaded = False

    @property
    def name(self) -> str:
        return str(self.descriptor.model_name)

    @property
    def version(self) -> str:
        return str(self.descriptor.model_version)

    @property
    def provider_name(self) -> str:
        return f"openvino_{self.device.lower()}"

    @property
    def provider_status(self) -> DetectorProviderStatus:
        return DetectorProviderStatus(
            configured_provider="openvino",
            active_provider=self.provider_name,
            available=self.loaded,
            fallback_used=False,
            reason=None,
            model_name=self.name,
            model_version=self.version,
            supported_classes=("person", "car"),
            unsupported_classes=("van",),
            device=f"{self.device}.0" if self.device != "AUTO" else "AUTO",
            runtime_label=("Intel OpenVINO GPU" if self.device == "GPU" else "OpenVINO CPU"),
            model_precision="FP16",
            input_resolution=(640, 640),
        )

    def load(self) -> None:
        if self.device in self.failing_devices:
            raise DetectorNotAvailableError(f"{self.device} unavailable")
        self.loaded = True

    def detect(self, packet: FramePacket) -> Any:
        raise AssertionError(f"not used: {packet.sequence_number}")


def _settings(model_path: Path, *, strict: bool, device: str = "GPU") -> EdgeSettings:
    return EdgeSettings(
        _env_file=None,
        EDGE_AGENT_AI_ENABLED=True,
        EDGE_DETECTOR_PROVIDER="openvino",
        EDGE_DETECTOR_STRICT=strict,
        EDGE_OPENVINO_DEVICE=device,
        EDGE_AGENT_AI_MODEL_PATH=model_path,
        EDGE_AGENT_AI_MODEL_NAME="yolov8n",
        EDGE_AGENT_AI_MODEL_SHA256="0" * 64,
    )


def test_capability_detection_reports_missing_runtime(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        "visionguard_edge.openvino_capabilities.importlib.util.find_spec",
        lambda _name: None,
    )

    report = detect_openvino_capabilities(
        requested_device="GPU",
        model_path=None,
        model_precision="FP16",
    )

    assert report.installed is False
    assert report.gpu_available is False
    assert report.failure_reason == "openvino_not_installed"


def test_capability_initialization_failure_preserves_installed_state(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class FailingCore:
        def __init__(self) -> None:
            raise RuntimeError("unavailable")

    monkeypatch.setattr(
        "visionguard_edge.openvino_capabilities.importlib.util.find_spec",
        lambda _name: object(),
    )
    monkeypatch.setitem(
        sys.modules,
        "openvino",
        SimpleNamespace(__version__="test-version", Core=FailingCore),
    )

    report = detect_openvino_capabilities(
        requested_device="GPU",
        model_path=None,
        model_precision="FP16",
    )

    assert report.installed is True
    assert report.version == "test-version"
    assert report.failure_reason == "openvino_initialization_failed:RuntimeError"


def test_capability_detection_reports_devices(monkeypatch: pytest.MonkeyPatch) -> None:
    class FakeCore:
        available_devices = ["CPU", "GPU"]

        def get_property(self, device: str, _property_name: str) -> str:
            return "Intel Arc Test" if device == "GPU" else "Intel CPU Test"

    monkeypatch.setattr(
        "visionguard_edge.openvino_capabilities.importlib.util.find_spec",
        lambda _name: object(),
    )
    monkeypatch.setitem(
        sys.modules,
        "openvino",
        SimpleNamespace(__version__="test-version", Core=FakeCore),
    )

    report = detect_openvino_capabilities(
        requested_device="GPU",
        model_path=None,
        model_precision="FP16",
        active_detector_provider="openvino_gpu",
    )

    assert report.available_devices == ("CPU", "GPU")
    assert report.selected_device == "GPU"
    assert report.gpu_model == "Intel Arc Test"


def test_strict_openvino_refuses_silent_fallback(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    model = tmp_path / "model.onnx"
    model.write_bytes(b"test")
    FakeOpenVinoDetector.failing_devices = {"GPU"}
    monkeypatch.setattr(detector_factory, "IntelOpenVinoDetector", FakeOpenVinoDetector)

    with pytest.raises(DetectorNotAvailableError, match="openvino_gpu_initialization_failed"):
        detector_factory.select_object_detector(
            _settings(model, strict=True),
            candidate_confidence_floor=0.2,
            profile_provider_order=("CPUExecutionProvider",),
        )


def test_normal_openvino_falls_back_from_gpu_to_openvino_cpu(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    model = tmp_path / "model.onnx"
    model.write_bytes(b"test")
    FakeOpenVinoDetector.failing_devices = {"GPU"}
    monkeypatch.setattr(detector_factory, "IntelOpenVinoDetector", FakeOpenVinoDetector)

    selection = detector_factory.select_object_detector(
        _settings(model, strict=False),
        candidate_confidence_floor=0.2,
        profile_provider_order=("CPUExecutionProvider",),
    )

    assert selection.status.active_provider == "openvino_cpu"
    assert selection.status.device == "CPU.0"
    assert selection.status.fallback_used is True
    assert selection.status.reason == "openvino_gpu_unavailable"


def test_normal_openvino_falls_back_to_existing_onnx_cpu(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    model = tmp_path / "model.onnx"
    model.write_bytes(b"test")
    FakeOpenVinoDetector.failing_devices = {"GPU", "CPU"}
    monkeypatch.setattr(detector_factory, "IntelOpenVinoDetector", FakeOpenVinoDetector)
    fallback = FakeOpenVinoDetector(
        SimpleNamespace(model_name="yolov8n", model_version="1"), device="CPU"
    )
    fallback.loaded = True
    captured: dict[str, object] = {}

    def fake_onnx_selection(_settings: EdgeSettings, **kwargs: object) -> Any:
        captured.update(kwargs)
        return detector_factory.DetectorSelection(
            fallback,
            DetectorProviderStatus(
                configured_provider="openvino",
                active_provider="onnx_cpu",
                available=True,
                fallback_used=True,
                reason=str(kwargs.get("reason")),
                model_name="yolov8n",
                model_version="1",
                supported_classes=("person", "car"),
                unsupported_classes=("van",),
                device="CPU",
                runtime_label="ONNX Runtime CPU",
                input_resolution=(640, 640),
            ),
        )

    monkeypatch.setattr(detector_factory, "_onnx_selection", fake_onnx_selection)

    selection = detector_factory.select_object_detector(
        _settings(model, strict=False),
        candidate_confidence_floor=0.2,
        profile_provider_order=("CPUExecutionProvider",),
    )

    assert selection.status.active_provider == "onnx_cpu"
    assert captured["provider_order"] == ("CPUExecutionProvider",)
    assert captured["fallback_used"] is True
    assert captured["reason"] == "openvino_gpu_initialization_failed"


def test_openvino_supported_and_unsupported_classes_remain_explicit(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    model = tmp_path / "model.onnx"
    model.write_bytes(b"test")
    FakeOpenVinoDetector.failing_devices = set()
    monkeypatch.setattr(detector_factory, "IntelOpenVinoDetector", FakeOpenVinoDetector)

    selection = detector_factory.select_object_detector(
        _settings(model, strict=True),
        candidate_confidence_floor=0.2,
        profile_provider_order=("CPUExecutionProvider",),
    )

    assert selection.status.supported_classes == (
        "person",
        "bicycle",
        "car",
        "motorcycle",
        "bus",
        "truck",
    )
    assert "van" in selection.status.unsupported_classes
    assert "scooter" in selection.status.unsupported_classes


@pytest.mark.openvino_gpu
@pytest.mark.skipif(
    os.getenv("VISIONGUARD_RUN_OPENVINO_GPU_TEST") != "1",
    reason="requires explicit Intel OpenVINO GPU opt-in",
)
def test_real_openvino_gpu_loads_approved_model() -> None:
    settings = EdgeSettings(_env_file=None)
    model = settings.ai_model_path
    if model is None or not model.is_file() or not settings.ai_model_sha256:
        pytest.skip("approved model configuration is unavailable")
    detector = IntelOpenVinoDetector(
        descriptor=SimpleNamespace(
            model_name=settings.ai_model_name or "yolov8n",
            model_version="1.0.0",
            model_path=str(model),
            expected_sha256=settings.ai_model_sha256,
            input_width=settings.ai_input_width,
            input_height=settings.ai_input_height,
        ),
        device="GPU",
        model_precision=settings.openvino_model_precision,
        confidence_threshold=settings.ai_candidate_confidence_floor,
        nms_threshold=settings.ai_nms_threshold,
        warm_up_runs=1,
    )
    detector.load()
    assert detector.provider_status.active_provider == "openvino_gpu"
    assert str(detector.provider_status.device).startswith("GPU")
