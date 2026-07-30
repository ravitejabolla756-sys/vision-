"""
ONNX Object detector implementation.
Uses the ONNX Runtime adapter and pre/post-processing utilities.
"""

from __future__ import annotations

import time
from dataclasses import replace

import numpy as np

from visionguard_edge.detection.contracts import (
    BoundingBox,
    Detection,
    DetectorInferenceError,
    DetectorProviderStatus,
    FramePacket,
    InferenceResult,
    ModelDescriptor,
    ObjectDetector,
)
from visionguard_edge.detection.onnx_runtime import OnnxInferenceRuntime
from visionguard_edge.detection.processing import (
    map_boxes_to_source,
    non_maximum_suppression,
    normalize_to_tensor,
    resize_letterbox,
)

COCO_CLASS_NAMES: tuple[str, ...] = (
    "person",
    "bicycle",
    "car",
    "motorcycle",
    "airplane",
    "bus",
    "train",
    "truck",
    "boat",
    "traffic light",
    "fire hydrant",
    "stop sign",
    "parking meter",
    "bench",
    "bird",
    "cat",
    "dog",
    "horse",
    "sheep",
    "cow",
    "elephant",
    "bear",
    "zebra",
    "giraffe",
    "backpack",
    "umbrella",
    "handbag",
    "tie",
    "suitcase",
    "frisbee",
    "skis",
    "snowboard",
    "sports ball",
    "kite",
    "baseball bat",
    "baseball glove",
    "skateboard",
    "surfboard",
    "tennis racket",
    "bottle",
    "wine glass",
    "cup",
    "fork",
    "knife",
    "spoon",
    "bowl",
    "banana",
    "apple",
    "sandwich",
    "orange",
    "broccoli",
    "carrot",
    "hot dog",
    "pizza",
    "donut",
    "cake",
    "chair",
    "couch",
    "potted plant",
    "bed",
    "dining table",
    "toilet",
    "tv",
    "laptop",
    "mouse",
    "remote",
    "keyboard",
    "cell phone",
    "microwave",
    "oven",
    "toaster",
    "sink",
    "refrigerator",
    "book",
    "clock",
    "vase",
    "scissors",
    "teddy bear",
    "hair drier",
    "toothbrush",
)


def coco_class_name(class_id: int) -> str:
    if 0 <= class_id < len(COCO_CLASS_NAMES):
        return COCO_CLASS_NAMES[class_id]
    return f"class_{class_id}"


class OnnxObjectDetector(ObjectDetector):
    """
    ONNX Object Detector conforming to the ObjectDetector interface.
    """

    def __init__(
        self,
        descriptor: ModelDescriptor,
        confidence_threshold: float = 0.45,
        nms_threshold: float = 0.45,
        enable_gpu: bool = False,
        allowed_class_names: set[str] | None = None,
        provider_order: tuple[str, ...] | None = None,
        allow_fallback: bool = True,
        gpu_memory_limit_bytes: int | None = None,
        warm_up_runs: int = 0,
    ) -> None:
        self._descriptor = descriptor
        self.confidence_threshold = confidence_threshold
        self.nms_threshold = nms_threshold
        self.allowed_class_names = allowed_class_names
        self._runtime = OnnxInferenceRuntime(
            enable_gpu=enable_gpu,
            provider_order=provider_order,
            allow_fallback=allow_fallback,
            gpu_memory_limit_bytes=gpu_memory_limit_bytes,
        )
        self._warm_up_runs = warm_up_runs
        self._is_loaded = False

    @property
    def name(self) -> str:
        return self._descriptor.model_name

    @property
    def version(self) -> str:
        return self._descriptor.model_version

    @property
    def provider_name(self) -> str:
        selected = self._runtime.get_info().get("selected_provider")
        return {
            "CPUExecutionProvider": "onnx_cpu",
            "OpenVINOExecutionProvider": "onnx_openvino",
            "CUDAExecutionProvider": "onnx_cuda",
            "TensorrtExecutionProvider": "onnx_tensorrt",
        }.get(str(selected), "existing_onnx")

    @property
    def provider_status(self) -> DetectorProviderStatus:
        runtime = self._runtime.get_info()
        selected_provider = str(runtime.get("selected_provider", ""))
        device = {
            "CPUExecutionProvider": "CPU",
            "OpenVINOExecutionProvider": "OPENVINO",
            "CUDAExecutionProvider": "CUDA",
            "TensorrtExecutionProvider": "TENSORRT",
        }.get(selected_provider)
        runtime_label = {
            "CPUExecutionProvider": "ONNX Runtime CPU",
            "OpenVINOExecutionProvider": "ONNX Runtime OpenVINO",
            "CUDAExecutionProvider": "ONNX Runtime CUDA",
            "TensorrtExecutionProvider": "ONNX Runtime TensorRT",
        }.get(selected_provider)
        return DetectorProviderStatus(
            configured_provider="existing_onnx",
            active_provider=self.provider_name,
            available=runtime.get("status") == "ready",
            fallback_used=bool(runtime.get("fallback_used", False)),
            reason=None if runtime.get("status") == "ready" else "onnx_runtime_unavailable",
            model_name=self.name,
            model_version=self.version,
            supported_classes=("person", "bicycle", "car", "motorcycle", "bus", "truck"),
            unsupported_classes=("van", "scooter", "auto_rickshaw", "mini_truck"),
            device=device,
            runtime_label=runtime_label,
            input_resolution=(self._descriptor.input_width, self._descriptor.input_height),
        )

    def load(self) -> None:
        """Load and initialize model session."""
        self._runtime.initialize(self._descriptor)
        self._runtime.warm_up(
            input_width=self._descriptor.input_width,
            input_height=self._descriptor.input_height,
            runs=self._warm_up_runs,
        )
        self._is_loaded = True

    def unload(self) -> None:
        """Unload detector."""
        self._runtime._session = None
        self._is_loaded = False

    def is_loaded(self) -> bool:
        return self._is_loaded

    def detect(self, packet: FramePacket) -> InferenceResult:
        """Run object detection on input frame packet."""
        if not self._is_loaded:
            self.load()

        start_time = time.perf_counter()

        # Step 1: Pre-processing
        target_w = self._descriptor.input_width
        target_h = self._descriptor.input_height

        try:
            letterboxed, scale, pad_left, pad_top = resize_letterbox(
                packet.buffer, packet.width, packet.height, target_w, target_h, packet.pixel_format
            )

            # Normalization and transpose to tensor shape (1, 3, target_h, target_w)
            input_tensor = normalize_to_tensor(letterboxed)
        except Exception as exc:
            raise DetectorInferenceError(f"Pre-processing failed: {str(exc)}") from exc

        # Step 2: Inference via the runtime adapter
        if not self._runtime._session:
            raise DetectorInferenceError("ONNX session is uninitialized.")

        input_name = self._runtime._session.get_inputs()[0].name
        inputs = {input_name: input_tensor}

        outputs = self._runtime.run_inference(inputs)

        # Step 3: Post-processing
        output_data = outputs[0]
        if output_data.ndim == 3:
            output_data = output_data[0]

        # YOLO format checks
        if output_data.shape[0] > output_data.shape[1]:
            pass
        else:
            # transpose to (num_boxes, 4 + num_classes)
            output_data = output_data.T

        boxes_list = []
        scores_list = []
        class_ids_list = []

        for row in output_data:
            cx, cy, w, h = row[0:4]
            scores = row[4:]
            class_id = np.argmax(scores)
            confidence = scores[class_id]
            class_name = coco_class_name(int(class_id))

            if confidence >= self.confidence_threshold and (
                self.allowed_class_names is None or class_name in self.allowed_class_names
            ):
                # center coordinates (cx, cy, w, h) to corners (x1, y1, x2, y2)
                x1 = cx - w / 2
                y1 = cy - h / 2
                x2 = cx + w / 2
                y2 = cy + h / 2
                boxes_list.append([x1, y1, x2, y2])
                scores_list.append(confidence)
                class_ids_list.append(class_id)

        boxes = np.array(boxes_list, dtype=np.float32)
        scores = np.array(scores_list, dtype=np.float32)
        class_ids = np.array(class_ids_list, dtype=np.int32)

        # Apply Non-Maximum Suppression (NMS)
        keep_indices = non_maximum_suppression(boxes, scores, class_ids, self.nms_threshold)

        # Map coordinates back to source frame size
        final_boxes = boxes[keep_indices]
        final_scores = scores[keep_indices]
        final_class_ids = class_ids[keep_indices]

        mapped_boxes = map_boxes_to_source(
            final_boxes, scale, pad_left, pad_top, packet.width, packet.height
        )

        detections = []
        for box, score, cid in zip(mapped_boxes, final_scores, final_class_ids, strict=True):
            x1 = float(np.clip(box[0] / packet.width, 0.0, 1.0))
            y1 = float(np.clip(box[1] / packet.height, 0.0, 1.0))
            x2 = float(np.clip(box[2] / packet.width, 0.0, 1.0))
            y2 = float(np.clip(box[3] / packet.height, 0.0, 1.0))

            x1, x2 = min(x1, x2), max(x1, x2)
            y1, y2 = min(y1, y2), max(y1, y2)

            if x2 - x1 < 1e-4:
                if x2 < 1.0 - 1e-4:
                    x2 += 1e-4
                else:
                    x1 -= 1e-4
            if y2 - y1 < 1e-4:
                if y2 < 1.0 - 1e-4:
                    y2 += 1e-4
                else:
                    y1 -= 1e-4

            norm_box = BoundingBox(
                x1=x1,
                y1=y1,
                x2=x2,
                y2=y2,
                is_normalized=True,
            )
            detections.append(
                Detection(
                    class_id=int(cid),
                    class_name=coco_class_name(int(cid)),
                    confidence=float(score),
                    bounding_box=norm_box,
                    original_model_class=coco_class_name(int(cid)),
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

        duration_ms = (time.perf_counter() - start_time) * 1000.0
        normalized_detections = tuple(
            replace(detection, inference_latency_ms=duration_ms) for detection in detections
        )

        return InferenceResult(
            camera_id=packet.camera_id,
            frame_timestamp=packet.captured_at,
            model_name=self.name,
            model_version=self.version,
            inference_duration_ms=duration_ms,
            detections=normalized_detections,
            provider_name=self.provider_name,
        )
