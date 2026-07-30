from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from visionguard_edge.config import EdgeSettings
from visionguard_edge.detection.contracts import (
    DetectorError,
    DetectorNotAvailableError,
    DetectorProviderStatus,
    ModelDescriptor,
    ObjectDetector,
)
from visionguard_edge.detection.nvdcf import NvDCFTrackingAdapter
from visionguard_edge.detectors.deepstream import (
    NVIDIA_TARGET_CLASSES,
    DeepStreamMetadataClient,
    LoopbackDeepStreamClient,
    NvidiaDeepStreamConfig,
    NvidiaDeepStreamDetector,
)
from visionguard_edge.detectors.null_detector import NullObjectDetector
from visionguard_edge.detectors.onnx_person import OnnxObjectDetector
from visionguard_edge.detectors.openvino import IntelOpenVinoDetector

ONNX_SUPPORTED_CLASSES: tuple[str, ...] = (
    "person",
    "bicycle",
    "car",
    "motorcycle",
    "bus",
    "truck",
)


@dataclass(frozen=True, slots=True)
class DetectorSelection:
    detector: ObjectDetector
    status: DetectorProviderStatus


def select_object_detector(
    settings: EdgeSettings,
    *,
    candidate_confidence_floor: float,
    profile_provider_order: tuple[str, ...],
    deepstream_client: DeepStreamMetadataClient | None = None,
) -> DetectorSelection:
    configured = settings.detector_provider
    if not settings.ai_enabled:
        detector = NullObjectDetector(
            configured_provider=configured,
            reason="detector_disabled",
        )
        return DetectorSelection(detector, detector.provider_status)
    if configured == "openvino":
        return _openvino_selection(
            settings,
            candidate_confidence_floor=candidate_confidence_floor,
            strict=settings.detector_strict,
        )

    if configured == "nvidia_deepstream":
        try:
            nvidia_detector = _build_deepstream(settings, deepstream_client)
            nvidia_detector.load()
            return DetectorSelection(nvidia_detector, nvidia_detector.provider_status)
        except (DetectorError, ValueError):
            if not settings.allow_provider_fallback:
                unavailable_detector = NullObjectDetector(
                    configured_provider=configured,
                    reason="nvidia_provider_unavailable",
                )
                return DetectorSelection(
                    unavailable_detector,
                    unavailable_detector.provider_status,
                )
            return _onnx_selection(
                settings,
                configured_provider=configured,
                candidate_confidence_floor=candidate_confidence_floor,
                provider_order=("CPUExecutionProvider",),
                fallback_used=True,
                reason="nvidia_provider_unavailable",
            )

    provider_order = (
        ("CPUExecutionProvider",) if configured == "onnx_cpu" else profile_provider_order
    )
    return _onnx_selection(
        settings,
        configured_provider=configured,
        candidate_confidence_floor=candidate_confidence_floor,
        provider_order=provider_order,
        fallback_used=False,
        reason=None,
    )


def _openvino_selection(
    settings: EdgeSettings,
    *,
    candidate_confidence_floor: float,
    strict: bool,
) -> DetectorSelection:
    model_path = settings.openvino_model_path or settings.ai_model_path
    if model_path is None or not Path(model_path).is_file():
        if strict:
            raise DetectorNotAvailableError("OpenVINO model is unavailable in strict mode.")
        return _onnx_selection(
            settings,
            configured_provider="openvino",
            candidate_confidence_floor=candidate_confidence_floor,
            provider_order=("CPUExecutionProvider",),
            fallback_used=True,
            reason="openvino_model_unavailable",
        )
    descriptor = ModelDescriptor(
        model_name=settings.ai_model_name or "person",
        model_version="1.0.0",
        model_path=str(model_path),
        expected_sha256=settings.ai_model_sha256,
        input_width=settings.ai_input_width,
        input_height=settings.ai_input_height,
    )
    requested = settings.openvino_device
    candidates = _openvino_device_candidates(requested, strict)
    last_error: DetectorError | None = None
    for index, device in enumerate(candidates):
        detector = IntelOpenVinoDetector(
            descriptor,
            device=device,
            model_precision=settings.openvino_model_precision,
            confidence_threshold=candidate_confidence_floor,
            nms_threshold=settings.ai_nms_threshold,
            allowed_class_names=set(ONNX_SUPPORTED_CLASSES),
            warm_up_runs=settings.model_warmup_runs,
        )
        try:
            detector.load()
        except DetectorError as exc:
            last_error = exc
            continue
        runtime = detector.provider_status
        fallback_used = index > 0
        status = DetectorProviderStatus(
            configured_provider="openvino",
            active_provider=runtime.active_provider,
            available=True,
            fallback_used=fallback_used,
            reason=(None if not fallback_used else f"openvino_{requested.lower()}_unavailable"),
            model_name=detector.name,
            model_version=detector.version,
            supported_classes=ONNX_SUPPORTED_CLASSES,
            unsupported_classes=tuple(
                item for item in NVIDIA_TARGET_CLASSES if item not in ONNX_SUPPORTED_CLASSES
            ),
            device=runtime.device,
            runtime_label=runtime.runtime_label,
            model_precision=runtime.model_precision,
            input_resolution=runtime.input_resolution,
        )
        return DetectorSelection(detector, status)
    reason = f"openvino_{requested.lower()}_initialization_failed"
    if strict:
        detail = "unknown"
        if last_error is not None:
            detail = str(last_error)
        raise DetectorNotAvailableError(f"{reason}: {detail}") from last_error
    return _onnx_selection(
        settings,
        configured_provider="openvino",
        candidate_confidence_floor=candidate_confidence_floor,
        provider_order=("CPUExecutionProvider",),
        fallback_used=True,
        reason=reason,
    )


def _openvino_device_candidates(requested: str, strict: bool) -> tuple[str, ...]:
    if strict:
        return (requested,)
    if requested == "GPU":
        return ("GPU", "CPU")
    if requested == "AUTO":
        return ("AUTO", "CPU")
    return ("CPU",)


def _onnx_selection(
    settings: EdgeSettings,
    *,
    configured_provider: str,
    candidate_confidence_floor: float,
    provider_order: tuple[str, ...],
    fallback_used: bool,
    reason: str | None,
) -> DetectorSelection:
    model_path = settings.ai_model_path
    if model_path is None or not Path(model_path).is_file():
        detector = NullObjectDetector(
            configured_provider=configured_provider,
            reason="onnx_model_unavailable",
        )
        unavailable_status = detector.provider_status
        status = DetectorProviderStatus(
            configured_provider=configured_provider,
            active_provider=unavailable_status.active_provider,
            available=False,
            fallback_used=fallback_used,
            reason=reason or unavailable_status.reason,
            model_name=unavailable_status.model_name,
            model_version=unavailable_status.model_version,
            supported_classes=(),
            unsupported_classes=NVIDIA_TARGET_CLASSES,
        )
        return DetectorSelection(detector, status)
    descriptor = ModelDescriptor(
        model_name=settings.ai_model_name or "person",
        model_version="1.0.0",
        model_path=str(model_path),
        expected_sha256=settings.ai_model_sha256,
        input_width=settings.ai_input_width,
        input_height=settings.ai_input_height,
    )
    onnx_detector = OnnxObjectDetector(
        descriptor,
        confidence_threshold=candidate_confidence_floor,
        nms_threshold=settings.ai_nms_threshold,
        provider_order=provider_order,
        allow_fallback=settings.allow_provider_fallback,
        gpu_memory_limit_bytes=settings.onnx_gpu_memory_limit_bytes,
        warm_up_runs=settings.model_warmup_runs,
    )
    try:
        onnx_detector.load()
    except DetectorError:
        unavailable = NullObjectDetector(
            configured_provider=configured_provider,
            reason="onnx_provider_unavailable",
        )
        status = DetectorProviderStatus(
            configured_provider=configured_provider,
            active_provider="unavailable",
            available=False,
            fallback_used=fallback_used,
            reason=(
                "nvidia_and_onnx_providers_unavailable"
                if reason == "nvidia_provider_unavailable"
                else "onnx_provider_unavailable"
            ),
            model_name=unavailable.name,
            model_version=unavailable.version,
            supported_classes=(),
            unsupported_classes=NVIDIA_TARGET_CLASSES,
        )
        return DetectorSelection(unavailable, status)
    runtime_status = onnx_detector.provider_status
    status = DetectorProviderStatus(
        configured_provider=configured_provider,
        active_provider=runtime_status.active_provider,
        available=True,
        fallback_used=fallback_used or runtime_status.fallback_used,
        reason=reason,
        model_name=onnx_detector.name,
        model_version=onnx_detector.version,
        supported_classes=ONNX_SUPPORTED_CLASSES,
        unsupported_classes=tuple(
            item for item in NVIDIA_TARGET_CLASSES if item not in ONNX_SUPPORTED_CLASSES
        ),
        device=runtime_status.device,
        runtime_label=runtime_status.runtime_label,
        model_precision=runtime_status.model_precision,
        input_resolution=runtime_status.input_resolution,
    )
    return DetectorSelection(onnx_detector, status)


def _build_deepstream(
    settings: EdgeSettings,
    client: DeepStreamMetadataClient | None,
) -> NvidiaDeepStreamDetector:
    mapping = _string_mapping(settings.nvidia_class_mapping_json)
    thresholds = _confidence_thresholds(settings)
    metadata_client = client or LoopbackDeepStreamClient(
        settings.deepstream_metadata_endpoint,
        timeout_seconds=settings.deepstream_request_timeout_seconds,
        token=settings.deepstream_ipc_token,
    )
    tracker = NvDCFTrackingAdapter(
        lost_track_timeout_seconds=max(
            settings.ai_maximum_lost_track_seconds,
            settings.ai_vehicle_maximum_lost_track_seconds,
        ),
        confirmation_hits=2,
        class_lock_hits=3,
        centroid_history_size=32,
    )
    return NvidiaDeepStreamDetector(
        client=metadata_client,
        config=NvidiaDeepStreamConfig(
            model_family=settings.nvidia_model_family,
            model_version=settings.nvidia_model_version,
            class_mapping=mapping,
            confidence_thresholds=thresholds,
            stale_tolerance_ms=settings.deepstream_stale_tolerance_ms,
            backoff_base_seconds=settings.deepstream_backoff_base_seconds,
            backoff_max_seconds=settings.deepstream_backoff_max_seconds,
        ),
        tracker=tracker,
    )


def _string_mapping(raw: str) -> dict[str, str]:
    try:
        value = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ValueError("NVIDIA class mapping must be valid JSON.") from exc
    if not isinstance(value, dict) or any(
        not isinstance(key, str) or not isinstance(target, str) for key, target in value.items()
    ):
        raise ValueError("NVIDIA class mapping must be a string-to-string object.")
    return {
        _normalize_class_name(key): _normalize_class_name(target) for key, target in value.items()
    }


def _confidence_thresholds(settings: EdgeSettings) -> dict[str, float]:
    defaults = {
        class_name: (
            settings.ai_confidence_threshold
            if class_name == "person"
            else settings.ai_vehicle_confidence_threshold
        )
        for class_name in NVIDIA_TARGET_CLASSES
    }
    try:
        value = json.loads(settings.nvidia_confidence_thresholds_json)
    except json.JSONDecodeError as exc:
        raise ValueError("NVIDIA confidence thresholds must be valid JSON.") from exc
    if not isinstance(value, dict):
        raise ValueError("NVIDIA confidence thresholds must be a JSON object.")
    for key, threshold in value.items():
        canonical = _normalize_class_name(str(key))
        if canonical not in NVIDIA_TARGET_CLASSES or not isinstance(threshold, (int, float)):
            raise ValueError("NVIDIA confidence thresholds contain an unsupported class.")
        numeric = float(threshold)
        if not 0.0 <= numeric <= 1.0:
            raise ValueError("NVIDIA confidence thresholds must be normalized.")
        defaults[canonical] = numeric
    return defaults


def _normalize_class_name(value: str) -> str:
    return value.strip().lower().replace("-", "_").replace(" ", "_")
