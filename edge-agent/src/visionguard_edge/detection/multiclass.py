from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

from visionguard_edge.detection.contracts import BoundingBox, Detection

ObjectClass = Literal[
    "person",
    "car",
    "bus",
    "van",
    "truck",
    "motorcycle",
    "bicycle",
]

OBJECT_CLASSES: tuple[ObjectClass, ...] = (
    "person",
    "car",
    "bus",
    "van",
    "truck",
    "motorcycle",
    "bicycle",
)

COCO_OBJECT_CLASS_IDS: dict[int, ObjectClass] = {
    0: "person",
    1: "bicycle",
    2: "car",
    3: "motorcycle",
    5: "bus",
    7: "truck",
}

DEFAULT_CLASS_ALIASES: dict[str, ObjectClass] = {
    "motorbike": "motorcycle",
    "pedestrian": "person",
}

DEFAULT_CONFIDENCE_THRESHOLDS: dict[ObjectClass, float] = {
    "person": 0.45,
    "car": 0.35,
    "bus": 0.35,
    "van": 0.35,
    "truck": 0.35,
    "motorcycle": 0.35,
    "bicycle": 0.35,
}

DEFAULT_MINIMUM_AREAS: dict[ObjectClass, float] = {
    "person": 0.0002,
    "car": 0.0002,
    "bus": 0.0002,
    "van": 0.0002,
    "truck": 0.0002,
    "motorcycle": 0.00015,
    "bicycle": 0.00015,
}


@dataclass(frozen=True, slots=True)
class MultiClassDetectionConfig:
    enabled_classes: tuple[ObjectClass, ...] = OBJECT_CLASSES
    confidence_thresholds: dict[ObjectClass, float] = field(
        default_factory=lambda: dict(DEFAULT_CONFIDENCE_THRESHOLDS)
    )
    minimum_areas: dict[ObjectClass, float] = field(
        default_factory=lambda: dict(DEFAULT_MINIMUM_AREAS)
    )
    class_aliases: dict[str, ObjectClass] = field(
        default_factory=lambda: dict(DEFAULT_CLASS_ALIASES)
    )
    minimum_width: float = 0.002
    minimum_height: float = 0.002

    def __post_init__(self) -> None:
        if not self.enabled_classes:
            raise ValueError("At least one multi-class detection class is required.")
        if any(item not in OBJECT_CLASSES for item in self.enabled_classes):
            raise ValueError("The multi-class detection configuration contains an unknown class.")
        for value in self.confidence_thresholds.values():
            if not 0.0 <= value <= 1.0:
                raise ValueError("Class confidence thresholds must be between zero and one.")
        for value in self.minimum_areas.values():
            if not 0.0 < value <= 1.0:
                raise ValueError("Class minimum areas must be greater than zero and at most one.")
        if not 0.0 < self.minimum_width <= 1.0:
            raise ValueError("Minimum detection width must be greater than zero and at most one.")
        if not 0.0 < self.minimum_height <= 1.0:
            raise ValueError("Minimum detection height must be greater than zero and at most one.")

    @property
    def candidate_floor(self) -> float:
        return min(
            self.confidence_thresholds.get(item, DEFAULT_CONFIDENCE_THRESHOLDS[item])
            for item in self.enabled_classes
        )


def canonical_object_class(
    detection: Detection,
    aliases: dict[str, ObjectClass] | None = None,
) -> ObjectClass | None:
    original = detection.original_model_class or detection.class_name
    normalized = _normalize_class_name(original)
    configured_aliases = DEFAULT_CLASS_ALIASES if aliases is None else aliases
    if normalized in configured_aliases:
        return configured_aliases[normalized]
    if normalized in OBJECT_CLASSES:
        return normalized
    return COCO_OBJECT_CLASS_IDS.get(detection.class_id)


def filter_multiclass_detections(
    detections: tuple[Detection, ...],
    config: MultiClassDetectionConfig,
) -> tuple[Detection, ...]:
    enabled = set(config.enabled_classes)
    kept: list[Detection] = []
    for detection in detections:
        canonical = canonical_object_class(detection, config.class_aliases)
        if canonical is None or canonical not in enabled:
            continue
        threshold = config.confidence_thresholds.get(
            canonical, DEFAULT_CONFIDENCE_THRESHOLDS[canonical]
        )
        if detection.confidence < threshold:
            continue
        box = clipped_box(detection.bounding_box)
        width = box.x2 - box.x1
        height = box.y2 - box.y1
        minimum_area = config.minimum_areas.get(canonical, DEFAULT_MINIMUM_AREAS[canonical])
        if (
            width < config.minimum_width
            or height < config.minimum_height
            or width * height < minimum_area
        ):
            continue
        kept.append(
            Detection(
                class_id=detection.class_id,
                class_name=canonical,
                confidence=detection.confidence,
                bounding_box=box,
                track_id=detection.track_id,
                attributes=detection.attributes,
                keypoints=detection.keypoints,
                original_model_class=(detection.original_model_class or detection.class_name),
                camera_id=detection.camera_id,
                centroid=centroid(box),
                frame_timestamp=detection.frame_timestamp,
                captured_at=detection.captured_at,
                source_frame_width=detection.source_frame_width,
                source_frame_height=detection.source_frame_height,
                frame_id=detection.frame_id,
                inference_latency_ms=detection.inference_latency_ms,
                provider_name=detection.provider_name,
                model_version=detection.model_version,
            )
        )
    return tuple(kept)


def clipped_box(box: BoundingBox) -> BoundingBox:
    x1 = max(0.0, min(1.0, box.x1))
    y1 = max(0.0, min(1.0, box.y1))
    x2 = max(0.0, min(1.0, box.x2))
    y2 = max(0.0, min(1.0, box.y2))
    x1, x2 = min(x1, x2), max(x1, x2)
    y1, y2 = min(y1, y2), max(y1, y2)
    return BoundingBox(x1, y1, x2, y2, is_normalized=True)


def centroid(box: BoundingBox) -> tuple[float, float]:
    return (box.x1 + box.x2) / 2.0, (box.y1 + box.y2) / 2.0


def bottom_center(box: BoundingBox) -> tuple[float, float]:
    return (box.x1 + box.x2) / 2.0, box.y2


def _normalize_class_name(value: str) -> str:
    return value.strip().lower().replace("-", "_").replace(" ", "_")
