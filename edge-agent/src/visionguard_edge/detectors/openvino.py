from __future__ import annotations

import hashlib
import time
from dataclasses import replace
from pathlib import Path
from typing import Any

import numpy as np
import openvino as ov  # type: ignore[import-untyped]

from visionguard_edge.detection.contracts import (
    BoundingBox,
    Detection,
    DetectorInferenceError,
    DetectorNotAvailableError,
    DetectorProviderStatus,
    FramePacket,
    InferenceResult,
    ModelDescriptor,
    ObjectDetector,
)
from visionguard_edge.detection.processing import (
    map_boxes_to_source,
    non_maximum_suppression,
    normalize_to_tensor,
    resize_letterbox,
)
from visionguard_edge.detectors.onnx_person import coco_class_name


class IntelOpenVinoDetector(ObjectDetector):
    """Native OpenVINO detector with explicit device selection and no hidden fallback."""

    def __init__(
        self,
        descriptor: ModelDescriptor,
        *,
        device: str,
        model_precision: str,
        confidence_threshold: float,
        nms_threshold: float,
        allowed_class_names: set[str] | None = None,
        warm_up_runs: int = 0,
    ) -> None:
        self._descriptor = descriptor
        self._requested_device = device.upper()
        self._model_precision = model_precision.upper()
        self._confidence_threshold = confidence_threshold
        self._nms_threshold = nms_threshold
        self._allowed_class_names = allowed_class_names
        self._warm_up_runs = warm_up_runs
        self._compiled_model: Any | None = None
        self._input_name: str | None = None
        self._active_device: str | None = None

    @property
    def name(self) -> str:
        return self._descriptor.model_name

    @property
    def version(self) -> str:
        return self._descriptor.model_version

    @property
    def provider_name(self) -> str:
        device = (self._active_device or self._requested_device).upper()
        if device.startswith("GPU"):
            return "openvino_gpu"
        if device.startswith("CPU"):
            return "openvino_cpu"
        return "openvino_auto"

    @property
    def provider_status(self) -> DetectorProviderStatus:
        active = self._active_device
        return DetectorProviderStatus(
            configured_provider="openvino",
            active_provider=self.provider_name if active else "unavailable",
            available=active is not None,
            fallback_used=False,
            reason=None if active is not None else "openvino_not_loaded",
            model_name=self.name,
            model_version=self.version,
            supported_classes=("person", "bicycle", "car", "motorcycle", "bus", "truck"),
            unsupported_classes=("van", "scooter", "auto_rickshaw", "mini_truck"),
            device=active,
            runtime_label=_runtime_label(active),
            model_precision=self._model_precision,
            input_resolution=(self._descriptor.input_width, self._descriptor.input_height),
        )

    def load(self) -> None:
        model_path = Path(self._descriptor.model_path)
        _validate_model(model_path, self._descriptor.expected_sha256)
        try:
            core = ov.Core()
            devices = tuple(str(item) for item in core.available_devices)
            if self._requested_device != "AUTO" and not any(
                item.upper().startswith(self._requested_device) for item in devices
            ):
                raise DetectorNotAvailableError(
                    f"OpenVINO device {self._requested_device} is unavailable."
                )
            model = core.read_model(model_path)
            self._validate_shape(model)
            compiled = core.compile_model(model, self._requested_device)
            execution_devices = tuple(
                str(item) for item in compiled.get_property("EXECUTION_DEVICES")
            )
            active = execution_devices[0] if execution_devices else self._requested_device
            if self._requested_device == "GPU" and not active.upper().startswith("GPU"):
                raise DetectorNotAvailableError(
                    "Strict OpenVINO GPU compilation selected another device."
                )
            self._compiled_model = compiled
            self._input_name = compiled.input(0).any_name
            self._active_device = active
            self._warm_up()
        except DetectorNotAvailableError:
            raise
        except Exception as exc:
            self.unload()
            raise DetectorNotAvailableError(
                f"OpenVINO {self._requested_device} failed to load the approved model: "
                f"{type(exc).__name__}."
            ) from exc

    def unload(self) -> None:
        self._compiled_model = None
        self._input_name = None
        self._active_device = None

    def is_loaded(self) -> bool:
        return self._compiled_model is not None

    def detect(self, packet: FramePacket) -> InferenceResult:
        if self._compiled_model is None or self._input_name is None:
            self.load()
        compiled = self._compiled_model
        input_name = self._input_name
        if compiled is None or input_name is None:
            raise DetectorInferenceError("OpenVINO model is unavailable after initialization.")
        started = time.perf_counter()
        try:
            letterboxed, scale, pad_left, pad_top = resize_letterbox(
                packet.buffer,
                packet.width,
                packet.height,
                self._descriptor.input_width,
                self._descriptor.input_height,
                packet.pixel_format,
            )
            tensor = normalize_to_tensor(letterboxed)
            output_map = compiled({input_name: tensor})
            output_data = np.asarray(next(iter(output_map.values())))
            detections = self._postprocess(
                output_data,
                packet=packet,
                scale=scale,
                pad_left=pad_left,
                pad_top=pad_top,
            )
        except DetectorInferenceError:
            raise
        except Exception as exc:
            raise DetectorInferenceError(
                f"OpenVINO {self._requested_device} inference failed: {type(exc).__name__}."
            ) from exc
        duration_ms = (time.perf_counter() - started) * 1000.0
        normalized = tuple(replace(item, inference_latency_ms=duration_ms) for item in detections)
        return InferenceResult(
            camera_id=packet.camera_id,
            frame_timestamp=packet.captured_at,
            model_name=self.name,
            model_version=self.version,
            inference_duration_ms=duration_ms,
            detections=normalized,
            provider_name=self.provider_name,
        )

    def _validate_shape(self, model: Any) -> None:
        shape = tuple(int(item) for item in model.input(0).shape)
        expected = (1, 3, self._descriptor.input_height, self._descriptor.input_width)
        if shape != expected:
            raise DetectorNotAvailableError(
                f"OpenVINO model input shape {shape} does not match configured {expected}."
            )

    def _warm_up(self) -> None:
        if self._warm_up_runs <= 0 or self._compiled_model is None or self._input_name is None:
            return
        tensor = np.zeros(
            (1, 3, self._descriptor.input_height, self._descriptor.input_width),
            dtype=np.float32,
        )
        try:
            for _ in range(self._warm_up_runs):
                self._compiled_model({self._input_name: tensor})
        except Exception as exc:
            raise DetectorInferenceError("OpenVINO warm-up failed.") from exc

    def _postprocess(
        self,
        output_data: np.ndarray[Any, Any],
        *,
        packet: FramePacket,
        scale: float,
        pad_left: int,
        pad_top: int,
    ) -> tuple[Detection, ...]:
        if output_data.ndim == 3:
            output_data = output_data[0]
        if output_data.shape[0] <= output_data.shape[1]:
            output_data = output_data.T
        boxes: list[list[float]] = []
        scores: list[float] = []
        class_ids: list[int] = []
        for row in output_data:
            class_id = int(np.argmax(row[4:]))
            confidence = float(row[4 + class_id])
            class_name = coco_class_name(class_id)
            if confidence < self._confidence_threshold:
                continue
            if (
                self._allowed_class_names is not None
                and class_name not in self._allowed_class_names
            ):
                continue
            cx, cy, width, height = (float(item) for item in row[:4])
            boxes.append([cx - width / 2, cy - height / 2, cx + width / 2, cy + height / 2])
            scores.append(confidence)
            class_ids.append(class_id)
        box_array = np.asarray(boxes, dtype=np.float32).reshape((-1, 4))
        score_array = np.asarray(scores, dtype=np.float32)
        class_array = np.asarray(class_ids, dtype=np.int32)
        keep = non_maximum_suppression(
            box_array,
            score_array,
            class_array,
            self._nms_threshold,
        )
        mapped = map_boxes_to_source(
            box_array[keep],
            scale,
            pad_left,
            pad_top,
            packet.width,
            packet.height,
        )
        detections: list[Detection] = []
        for box, score, class_id in zip(mapped, score_array[keep], class_array[keep], strict=True):
            x1 = float(np.clip(box[0] / packet.width, 0.0, 1.0))
            y1 = float(np.clip(box[1] / packet.height, 0.0, 1.0))
            x2 = float(np.clip(box[2] / packet.width, 0.0, 1.0))
            y2 = float(np.clip(box[3] / packet.height, 0.0, 1.0))
            x1, x2 = min(x1, x2), max(x1, x2)
            y1, y2 = min(y1, y2), max(y1, y2)
            if x2 - x1 < 1e-4 or y2 - y1 < 1e-4:
                continue
            class_name = coco_class_name(int(class_id))
            detections.append(
                Detection(
                    class_id=int(class_id),
                    class_name=class_name,
                    confidence=float(score),
                    bounding_box=BoundingBox(x1, y1, x2, y2, is_normalized=True),
                    original_model_class=class_name,
                    camera_id=packet.camera_id,
                    centroid=((x1 + x2) / 2.0, (y1 + y2) / 2.0),
                    frame_timestamp=packet.captured_at,
                    captured_at=packet.captured_at,
                    source_frame_width=packet.width,
                    source_frame_height=packet.height,
                    frame_id=packet.sequence_number,
                    provider_name=self.provider_name,
                    model_version=self.version,
                )
            )
        return tuple(detections)


def _validate_model(path: Path, expected_sha256: str | None) -> None:
    if not path.is_file() or path.suffix.lower() not in {".onnx", ".xml"}:
        raise DetectorNotAvailableError(
            "OpenVINO model path must be an existing ONNX or IR XML file."
        )
    if path.stat().st_size > 500 * 1024 * 1024:
        raise DetectorNotAvailableError("OpenVINO model exceeds secure size boundaries.")
    if expected_sha256 is None:
        return
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(65_536), b""):
            digest.update(block)
    if digest.hexdigest().lower() != expected_sha256.lower():
        raise DetectorNotAvailableError("OpenVINO model SHA-256 verification failed.")


def _runtime_label(device: str | None) -> str:
    normalized = "" if device is None else device.upper()
    if normalized.startswith("GPU"):
        return "Intel OpenVINO GPU"
    if normalized.startswith("CPU"):
        return "OpenVINO CPU"
    if normalized.startswith("AUTO"):
        return "OpenVINO AUTO"
    return "Unavailable"
