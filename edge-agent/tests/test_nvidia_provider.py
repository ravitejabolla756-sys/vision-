from __future__ import annotations

import uuid
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from visionguard_edge.config import EdgeSettings
from visionguard_edge.detection.contracts import (
    BoundingBox,
    DetectorInferenceError,
    DetectorNotAvailableError,
    DetectorProviderStatus,
    FramePacket,
)
from visionguard_edge.detection.counting import MultiCameraObjectCounter, MultiClassCountingConfig
from visionguard_edge.detection.nvdcf import NvDCFTrackingAdapter, NvDCFTrackMetadata
from visionguard_edge.detectors import factory as detector_factory
from visionguard_edge.detectors.deepstream import (
    DeepStreamBoundingBoxPayload,
    DeepStreamFramePayload,
    DeepStreamFrameRequest,
    DeepStreamHealthPayload,
    DeepStreamObjectPayload,
    NvidiaDeepStreamConfig,
    NvidiaDeepStreamDetector,
    validate_loopback_endpoint,
)
from visionguard_edge.nvidia_capabilities import CommandProbe, detect_nvidia_capabilities
from visionguard_edge.streams import CameraStreamManager


class FakeDeepStreamClient:
    def __init__(self, *, failing_camera: uuid.UUID | None = None) -> None:
        self.failing_camera = failing_camera
        self.requests: list[DeepStreamFrameRequest] = []

    def health(self) -> DeepStreamHealthPayload:
        return DeepStreamHealthPayload(
            status="ready",
            provider="nvidia_deepstream",
            model_family="tao_rtdetr",
            model_version="approved-1",
            supported_classes=["person", "car", "background-object"],
        )

    def resolve(self, request: DeepStreamFrameRequest) -> DeepStreamFramePayload:
        self.requests.append(request)
        if request.camera_id == self.failing_camera:
            raise DetectorInferenceError("simulated local metadata failure")
        return DeepStreamFramePayload(
            camera_id=request.camera_id,
            frame_id=request.frame_id,
            captured_at=request.captured_at,
            source_frame_width=request.source_frame_width,
            source_frame_height=request.source_frame_height,
            provider="nvidia_deepstream",
            model_version="approved-1",
            inference_latency_ms=7.5,
            objects=[
                DeepStreamObjectPayload(
                    class_id=0,
                    class_name="person",
                    confidence=0.91,
                    bounding_box=DeepStreamBoundingBoxPayload(
                        x1=0.1,
                        y1=0.1,
                        x2=0.3,
                        y2=0.7,
                    ),
                    track_id=11,
                    track_age_frames=3,
                    confirmed=True,
                ),
                DeepStreamObjectPayload(
                    class_id=99,
                    class_name="background-object",
                    confidence=0.99,
                    bounding_box=DeepStreamBoundingBoxPayload(
                        x1=0.6,
                        y1=0.1,
                        x2=0.8,
                        y2=0.4,
                    ),
                ),
            ],
        )


def _packet(camera_id: uuid.UUID, frame_id: int, captured_at: float = 100.0) -> FramePacket:
    return FramePacket(
        camera_id=camera_id,
        captured_at=captured_at,
        sequence_number=frame_id,
        width=640,
        height=480,
        pixel_format="rgb24",
        buffer=b"frame bytes remain inside the existing edge process",
    )


def _detector(
    client: FakeDeepStreamClient,
    *,
    clock: list[float] | None = None,
) -> NvidiaDeepStreamDetector:
    detector = NvidiaDeepStreamDetector(
        client=client,
        config=NvidiaDeepStreamConfig(
            model_family="tao_rtdetr",
            model_version="approved-1",
            class_mapping={},
            confidence_thresholds={"person": 0.5, "car": 0.5},
            stale_tolerance_ms=50.0,
            backoff_base_seconds=1.0,
            backoff_max_seconds=4.0,
        ),
        tracker=NvDCFTrackingAdapter(confirmation_hits=2),
        clock=(lambda: clock[0]) if clock is not None else (lambda: 0.0),
    )
    detector.load()
    return detector


def test_deepstream_endpoint_is_strictly_loopback_and_contains_no_credentials() -> None:
    assert validate_loopback_endpoint("http://127.0.0.1:8780") == "http://127.0.0.1:8780"
    assert validate_loopback_endpoint("http://localhost:8780/") == "http://localhost:8780"

    with pytest.raises(ValueError, match="loopback"):
        validate_loopback_endpoint("https://deepstream.example.com")
    with pytest.raises(ValueError, match="credentials"):
        validate_loopback_endpoint("http://user:password@127.0.0.1:8780")


def test_deepstream_lookup_contract_excludes_raw_frames_and_rtsp_credentials() -> None:
    fields = set(DeepStreamFrameRequest.model_fields)

    assert fields == {
        "camera_id",
        "frame_id",
        "captured_at",
        "source_frame_width",
        "source_frame_height",
    }
    assert not fields.intersection({"buffer", "rtsp_url", "username", "password", "token"})


def test_deepstream_metadata_is_normalized_and_nvdcf_tracks_are_preserved() -> None:
    camera_id = uuid.uuid4()
    detector = _detector(FakeDeepStreamClient())

    result = detector.detect(_packet(camera_id, 1))

    assert result.provider_name == "nvidia_deepstream"
    assert [item.class_name for item in result.detections] == ["person"]
    assert result.detections[0].original_model_class == "person"
    assert result.detections[0].frame_id == 1
    assert result.detections[0].captured_at == 100.0
    assert result.detections[0].inference_latency_ms == 7.5
    assert result.warnings == ("unmapped_class:background_object",)
    assert len(result.tracked_objects) == 1
    assert result.tracked_objects[0].track_id == 11
    assert result.tracked_objects[0].camera_id == camera_id
    assert result.tracked_objects[0].confirmed is True


def test_nvdcf_tracks_feed_existing_counter_without_duplicate_visits() -> None:
    camera_id = uuid.uuid4()
    detector = _detector(FakeDeepStreamClient())
    counter = MultiCameraObjectCounter()
    config = MultiClassCountingConfig(enabled=True, modes=())

    first_result = detector.detect(_packet(camera_id, 1, 100.0))
    first = counter.update(
        camera_id=camera_id,
        tracks=first_result.tracked_objects,
        config=config,
        timestamp=100.0,
    )
    second_result = detector.detect(_packet(camera_id, 2, 101.0))
    second = counter.update(
        camera_id=camera_id,
        tracks=second_result.tracked_objects,
        config=config,
        timestamp=101.0,
    )

    assert first.cumulative_unique["person"] == 1
    assert second.visible_now["person"] == 1
    assert second.cumulative_unique["person"] == 1


def test_deepstream_rejects_stale_or_mismatched_frame_metadata() -> None:
    class StaleClient(FakeDeepStreamClient):
        def resolve(self, request: DeepStreamFrameRequest) -> DeepStreamFramePayload:
            payload = super().resolve(request)
            return payload.model_copy(update={"captured_at": request.captured_at - 1.0})

    detector = _detector(StaleClient())

    with pytest.raises(DetectorInferenceError, match="stale"):
        detector.detect(_packet(uuid.uuid4(), 1))


def test_nvdcf_adapter_is_stable_and_isolated_per_camera() -> None:
    adapter = NvDCFTrackingAdapter(confirmation_hits=1)
    camera_a = uuid.uuid4()
    camera_b = uuid.uuid4()
    metadata = (
        NvDCFTrackMetadata(
            track_id=7,
            class_id=2,
            original_model_class="car",
            canonical_class="car",
            confidence=0.9,
            bounding_box=BoundingBox(0.1, 0.1, 0.3, 0.3),
            track_age_frames=2,
            confirmed=True,
        ),
    )

    first_a = adapter.update(
        camera_id=camera_a,
        frame_id=1,
        captured_at=1.0,
        tracks=metadata,
    )
    repeated_a = adapter.update(
        camera_id=camera_a,
        frame_id=1,
        captured_at=1.0,
        tracks=metadata,
    )
    first_b = adapter.update(
        camera_id=camera_b,
        frame_id=1,
        captured_at=1.0,
        tracks=metadata,
    )

    assert repeated_a == first_a
    assert first_a[0].track_id == first_b[0].track_id == 7
    assert first_a[0].camera_id == camera_a
    assert first_b[0].camera_id == camera_b
    adapter.reset_camera(camera_a)
    assert (
        adapter.update(
            camera_id=camera_a,
            frame_id=1,
            captured_at=2.0,
            tracks=metadata,
        )[0].first_seen
        == 2.0
    )


def test_deepstream_failure_backoff_is_isolated_per_camera() -> None:
    failed_camera = uuid.uuid4()
    healthy_camera = uuid.uuid4()
    clock = [10.0]
    detector = _detector(FakeDeepStreamClient(failing_camera=failed_camera), clock=clock)

    with pytest.raises(DetectorInferenceError):
        detector.detect(_packet(failed_camera, 1))
    with pytest.raises(DetectorInferenceError, match="temporarily unavailable"):
        detector.detect(_packet(failed_camera, 2))

    healthy_result = detector.detect(_packet(healthy_camera, 1))
    assert healthy_result.camera_id == healthy_camera
    assert detector.backoff_snapshot(healthy_camera)["failures"] == 0


def test_nvidia_capability_report_is_safe_and_honest_without_gpu() -> None:
    report = detect_nvidia_capabilities(
        active_detector_provider="onnx_cpu",
        resolve_executable=lambda _name: None,
        run_command=lambda _command: CommandProbe(return_code=1),
    )

    payload = report.safe_payload()
    assert payload["nvidia_gpu_available"] is False
    assert payload["supported_inference_precisions"] == []
    assert payload["active_detector_provider"] == "onnx_cpu"
    assert "credential" not in str(payload).lower()


def test_nvidia_capability_report_lists_available_local_runtime() -> None:
    def resolve(name: str) -> str:
        return name

    def run(command: tuple[str, ...]) -> CommandProbe:
        if "--query-gpu=name,memory.total" in command:
            return CommandProbe(return_code=0, stdout="NVIDIA Test GPU, 24576\n")
        if command[0] == "nvidia-smi":
            return CommandProbe(return_code=0, stdout="CUDA Version: 12.6")
        return CommandProbe(return_code=0, stdout="available")

    report = detect_nvidia_capabilities(
        active_detector_provider="nvidia_deepstream",
        resolve_executable=resolve,
        run_command=run,
    )

    assert report.nvidia_gpu_available is True
    assert report.gpu_model == "NVIDIA Test GPU"
    assert report.gpu_memory_mb == 24576
    assert report.supported_inference_precisions == ("FP32", "FP16", "INT8")
    assert report.deepstream_available is True


def test_configuration_selects_nvidia_provider() -> None:
    settings = EdgeSettings(
        _env_file=None,
        EDGE_AGENT_AI_ENABLED=True,
        EDGE_DETECTOR_PROVIDER="nvidia_deepstream",
        EDGE_AGENT_ALLOW_PROVIDER_FALLBACK=False,
        EDGE_AGENT_NVIDIA_MODEL_VERSION="approved-1",
    )

    selection = detector_factory.select_object_detector(
        settings,
        candidate_confidence_floor=0.2,
        profile_provider_order=("CPUExecutionProvider",),
        deepstream_client=FakeDeepStreamClient(),
    )

    assert selection.status.configured_provider == "nvidia_deepstream"
    assert selection.status.active_provider == "nvidia_deepstream"
    assert selection.status.available is True
    assert selection.status.fallback_used is False


def test_unavailable_nvidia_provider_falls_back_to_existing_onnx_cpu(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    model_path = tmp_path / "approved.onnx"
    model_path.write_bytes(b"test-only-placeholder")

    class UnavailableDeepStreamClient(FakeDeepStreamClient):
        def health(self) -> DeepStreamHealthPayload:
            raise DetectorNotAvailableError("unavailable")

    class FakeOnnxDetector:
        def __init__(self, *_args: Any, **_kwargs: Any) -> None:
            self.loaded = False

        @property
        def name(self) -> str:
            return "existing-onnx"

        @property
        def version(self) -> str:
            return "1.0.0"

        @property
        def provider_name(self) -> str:
            return "onnx_cpu"

        @property
        def provider_status(self) -> DetectorProviderStatus:
            return DetectorProviderStatus(
                configured_provider="onnx_cpu",
                active_provider="onnx_cpu",
                available=True,
                fallback_used=False,
                reason=None,
                model_name=self.name,
                model_version=self.version,
                supported_classes=("person", "car"),
            )

        def load(self) -> None:
            self.loaded = True

        def detect(self, packet: FramePacket) -> Any:
            raise AssertionError(f"not used in provider selection: {packet.camera_id}")

    monkeypatch.setattr(detector_factory, "OnnxObjectDetector", FakeOnnxDetector)
    settings = EdgeSettings(
        _env_file=None,
        EDGE_AGENT_AI_ENABLED=True,
        EDGE_DETECTOR_PROVIDER="nvidia_deepstream",
        EDGE_AGENT_ALLOW_PROVIDER_FALLBACK=True,
        EDGE_AGENT_AI_MODEL_PATH=model_path,
        EDGE_AGENT_NVIDIA_MODEL_VERSION="approved-1",
    )

    selection = detector_factory.select_object_detector(
        settings,
        candidate_confidence_floor=0.2,
        profile_provider_order=("CPUExecutionProvider",),
        deepstream_client=UnavailableDeepStreamClient(),
    )

    assert selection.status.configured_provider == "nvidia_deepstream"
    assert selection.status.active_provider == "onnx_cpu"
    assert selection.status.fallback_used is True
    assert selection.status.reason == "nvidia_provider_unavailable"


def test_no_valid_provider_marks_analyzer_unavailable() -> None:
    class UnavailableDeepStreamClient(FakeDeepStreamClient):
        def health(self) -> DeepStreamHealthPayload:
            raise DetectorNotAvailableError("unavailable")

    settings = EdgeSettings(
        _env_file=None,
        EDGE_AGENT_AI_ENABLED=True,
        EDGE_DETECTOR_PROVIDER="nvidia_deepstream",
        EDGE_AGENT_ALLOW_PROVIDER_FALLBACK=True,
        EDGE_AGENT_NVIDIA_MODEL_VERSION="approved-1",
    )

    selection = detector_factory.select_object_detector(
        settings,
        candidate_confidence_floor=0.2,
        profile_provider_order=("CPUExecutionProvider",),
        deepstream_client=UnavailableDeepStreamClient(),
    )

    assert selection.status.active_provider == "unavailable"
    assert selection.status.available is False
    assert selection.status.fallback_used is True
    assert selection.status.reason == "nvidia_provider_unavailable"


def test_camera_health_exposes_active_provider_without_local_paths() -> None:
    status = DetectorProviderStatus(
        configured_provider="nvidia_deepstream",
        active_provider="onnx_cpu",
        available=True,
        fallback_used=True,
        reason="nvidia_provider_unavailable",
        model_name="existing-onnx",
        model_version="1.0.0",
        supported_classes=("person", "car"),
        unsupported_classes=("scooter",),
    )
    manager = SimpleNamespace(detector_status=status)

    payload = CameraStreamManager._health(
        manager,
        uuid.uuid4(),
        "online",
        None,
    )
    metadata = payload["safe_metadata"]

    assert isinstance(metadata, dict)
    assert metadata["detector_provider"] == status.safe_metadata()
    serialized = str(payload).lower()
    assert "rtsp://" not in serialized
    assert "password" not in serialized
    assert "tensor" not in serialized
