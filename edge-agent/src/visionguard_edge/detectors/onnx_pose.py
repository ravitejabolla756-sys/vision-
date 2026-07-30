"""
Phase 10D: Pose estimation detector adapter and YOLO-pose preprocessing utilities.
"""

from __future__ import annotations

import time

import numpy as np

from visionguard_edge.detection.contracts import (
    BoundingBox,
    Detection,
    DetectorInferenceError,
    FramePacket,
    InferenceResult,
    ModelDescriptor,
    PoseDetector,
)
from visionguard_edge.detection.onnx_runtime import OnnxInferenceRuntime
from visionguard_edge.detection.processing import (
    map_boxes_to_source,
    normalize_to_tensor,
    resize_letterbox,
)


class OnnxPoseDetector(PoseDetector):
    """
    ONNX Pose Estimator adapter conforming to the PoseDetector interface.
    Accepts FramePacket and prior detections, runs local inference,
    and returns Detection objects enriched with keypoint tuples.
    """

    def __init__(
        self,
        descriptor: ModelDescriptor,
        enable_gpu: bool = False,
        *,
        provider_order: tuple[str, ...] | None = None,
        allow_fallback: bool = True,
        gpu_memory_limit_bytes: int | None = None,
        warm_up_runs: int = 0,
    ) -> None:
        self._descriptor = descriptor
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

    def load(self) -> None:
        """Initialize the ONNX inference runtime."""
        self._runtime.initialize(self._descriptor)
        self._runtime.warm_up(
            input_width=self._descriptor.input_width,
            input_height=self._descriptor.input_height,
            runs=self._warm_up_runs,
        )
        self._is_loaded = True

    def unload(self) -> None:
        """Release session."""
        self._runtime._session = None
        self._is_loaded = False

    def is_loaded(self) -> bool:
        return self._is_loaded

    def estimate_pose(
        self, packet: FramePacket, detections: tuple[Detection, ...]
    ) -> InferenceResult:
        """
        Estimate pose keypoints.
        Since YOLO-pose models are typically top-down or joint object-pose detectors,
        we run the YOLO-pose model directly on the full frame, then associate output
        poses with the prior tracks/detections using IoU bounding box overlap.
        """
        if not self._is_loaded:
            self.load()

        if not detections:
            return InferenceResult(
                camera_id=packet.camera_id,
                frame_timestamp=packet.captured_at,
                model_name=self.name,
                model_version=self.version,
                inference_duration_ms=0.0,
                detections=(),
            )

        start_time = time.perf_counter()

        target_w = self._descriptor.input_width
        target_h = self._descriptor.input_height

        try:
            letterboxed, scale, pad_left, pad_top = resize_letterbox(
                packet.buffer, packet.width, packet.height, target_w, target_h, packet.pixel_format
            )
            input_tensor = normalize_to_tensor(letterboxed)
        except Exception as exc:
            raise DetectorInferenceError(f"Pose pre-processing failed: {str(exc)}") from exc

        if not self._runtime._session:
            raise DetectorInferenceError("ONNX session is uninitialized.")

        input_name = self._runtime._session.get_inputs()[0].name
        inputs = {input_name: input_tensor}

        outputs = self._runtime.run_inference(inputs)
        output_data = outputs[0]

        if output_data.ndim == 3:
            output_data = output_data[0]

        # YOLO-pose output layout check:
        # Typically shape is (56, 8400) or similar where
        # 56 = 4 (bbox) + 1 (conf) + 17 * 3 (x, y, conf keypoints)
        if output_data.shape[0] > output_data.shape[1]:
            output_data = output_data.T

        pose_detections: list[Detection] = []

        for row in output_data:
            cx, cy, w, h = row[0:4]
            conf = row[4]
            # Keypoints are located starting from index 5
            # 17 keypoints, each has 3 values (x, y, conf)
            kp_data = row[5:]

            if conf >= 0.45:  # default confidence filter
                x1 = cx - w / 2
                y1 = cy - h / 2
                x2 = cx + w / 2
                y2 = cy + h / 2

                # Map bbox back to original frame size
                mapped_box = map_boxes_to_source(
                    np.array([[x1, y1, x2, y2]], dtype=np.float32),
                    scale,
                    pad_left,
                    pad_top,
                    packet.width,
                    packet.height,
                )[0]

                # Parse and scale keypoints back to original frame size
                kps = []
                for i in range(17):
                    kpx = kp_data[i * 3]
                    kpy = kp_data[i * 3 + 1]
                    kp_conf = kp_data[i * 3 + 2]

                    # Map keypoint coordinates from letterbox padded coordinates
                    kpx_mapped = (kpx - pad_left) / scale
                    kpy_mapped = (kpy - pad_top) / scale

                    # Clamp to image boundaries
                    kpx_mapped = float(np.clip(kpx_mapped, 0, packet.width))
                    kpy_mapped = float(np.clip(kpy_mapped, 0, packet.height))

                    kps.append((kpx_mapped, kpy_mapped, float(kp_conf)))

                x1 = float(np.clip(mapped_box[0] / packet.width, 0.0, 1.0))
                y1 = float(np.clip(mapped_box[1] / packet.height, 0.0, 1.0))
                x2 = float(np.clip(mapped_box[2] / packet.width, 0.0, 1.0))
                y2 = float(np.clip(mapped_box[3] / packet.height, 0.0, 1.0))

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

                bbox = BoundingBox(
                    x1=x1,
                    y1=y1,
                    x2=x2,
                    y2=y2,
                    is_normalized=True,
                )

                pose_detections.append(
                    Detection(
                        class_id=0,
                        class_name="person",
                        confidence=float(conf),
                        bounding_box=bbox,
                        keypoints=tuple(kps),
                    )
                )

        # Associate generated pose keypoints with input detections using IoU overlap
        enriched_detections: list[Detection] = []
        for prior in detections:
            best_iou = 0.0
            best_pose: Detection | None = None

            p_box = prior.bounding_box
            prior_coords = (p_box.x1, p_box.y1, p_box.x2, p_box.y2)

            for pose in pose_detections:
                pos_box = pose.bounding_box
                p_coords = (pos_box.x1, pos_box.y1, pos_box.x2, pos_box.y2)
                iou = self._compute_iou(prior_coords, p_coords)
                if iou > best_iou:
                    best_iou = iou
                    best_pose = pose

            if best_pose and best_iou >= 0.3:  # minimum overlap match
                # Enrich prior detection with keypoints
                enriched = Detection(
                    class_id=prior.class_id,
                    class_name=prior.class_name,
                    confidence=prior.confidence,
                    bounding_box=prior.bounding_box,
                    track_id=prior.track_id,
                    attributes=prior.attributes,
                    keypoints=best_pose.keypoints,
                    original_model_class=prior.original_model_class,
                    camera_id=prior.camera_id,
                    centroid=prior.centroid,
                    frame_timestamp=prior.frame_timestamp,
                    captured_at=prior.captured_at,
                    source_frame_width=prior.source_frame_width,
                    source_frame_height=prior.source_frame_height,
                    frame_id=prior.frame_id,
                    inference_latency_ms=prior.inference_latency_ms,
                    provider_name=prior.provider_name,
                    model_version=prior.model_version,
                )
                enriched_detections.append(enriched)
            else:
                # Keep prior detection unmodified without keypoints
                enriched_detections.append(prior)

        duration_ms = (time.perf_counter() - start_time) * 1000.0

        return InferenceResult(
            camera_id=packet.camera_id,
            frame_timestamp=packet.captured_at,
            model_name=self.name,
            model_version=self.version,
            inference_duration_ms=duration_ms,
            detections=tuple(enriched_detections),
        )

    def _compute_iou(
        self, box1: tuple[float, float, float, float], box2: tuple[float, float, float, float]
    ) -> float:
        x1 = max(box1[0], box2[0])
        y1 = max(box1[1], box2[1])
        x2 = min(box1[2], box2[2])
        y2 = min(box1[3], box2[3])

        intersection = max(0.0, x2 - x1) * max(0.0, y2 - y1)
        area1 = (box1[2] - box1[0]) * (box1[3] - box1[1])
        area2 = (box2[2] - box2[0]) * (box2[3] - box2[1])
        union = area1 + area2 - intersection

        if union <= 0.0:
            return 0.0
        return intersection / union
