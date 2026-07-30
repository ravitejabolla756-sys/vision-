from __future__ import annotations

from dataclasses import dataclass

from visionguard_edge.config_cache import CachedCamera
from visionguard_edge.detection.counting import (
    MultiClassCountingConfig,
    ObjectCountingLine,
    ObjectCountingZone,
)
from visionguard_edge.detection.multiclass import (
    DEFAULT_CONFIDENCE_THRESHOLDS,
    DEFAULT_MINIMUM_AREAS,
    OBJECT_CLASSES,
    MultiClassDetectionConfig,
    ObjectClass,
)


@dataclass(frozen=True, slots=True)
class MultiClassTrackerConfig:
    confidence_floor: float
    maximum_lost_frames: int
    confirmation_hits: int
    class_lock_hits: int
    centroid_history_size: int
    target_inference_fps: float


@dataclass(frozen=True, slots=True)
class MultiClassCameraConfig:
    detection: MultiClassDetectionConfig
    tracking: MultiClassTrackerConfig
    counting: MultiClassCountingConfig


def camera_multiclass_config(
    camera: CachedCamera | None,
    *,
    default_person_confidence: float,
    default_vehicle_confidence: float,
    default_person_area: float,
    default_vehicle_area: float,
    default_inference_fps: float,
    default_lost_seconds: float,
) -> MultiClassCameraConfig:
    source = None if camera is None else camera.object_counting
    classes = (
        OBJECT_CLASSES
        if source is None
        else tuple(_object_class(item) for item in source.count_classes)
    )
    thresholds = dict(DEFAULT_CONFIDENCE_THRESHOLDS)
    thresholds["person"] = default_person_confidence
    for object_class in OBJECT_CLASSES:
        if object_class != "person":
            thresholds[object_class] = default_vehicle_confidence
    areas = dict(DEFAULT_MINIMUM_AREAS)
    areas["person"] = default_person_area
    for object_class in OBJECT_CLASSES:
        if object_class != "person":
            areas[object_class] = default_vehicle_area

    if source is not None:
        thresholds.update(
            {_object_class(key): value for key, value in source.confidence_thresholds.items()}
        )
        areas.update({_object_class(key): value for key, value in source.minimum_box_areas.items()})

    detection = MultiClassDetectionConfig(
        enabled_classes=classes,
        confidence_thresholds=thresholds,
        minimum_areas=areas,
    )
    inference_fps = default_inference_fps if source is None else source.target_inference_fps
    lost_seconds = default_lost_seconds if source is None else source.lost_track_timeout_seconds
    tracking = MultiClassTrackerConfig(
        confidence_floor=detection.candidate_floor,
        maximum_lost_frames=max(1, round(lost_seconds * inference_fps)),
        confirmation_hits=1 if source is None else source.confirmation_hits,
        class_lock_hits=3 if source is None else source.class_lock_hits,
        centroid_history_size=32 if source is None else source.centroid_history_size,
        target_inference_fps=inference_fps,
    )
    counting = MultiClassCountingConfig(
        enabled=False if source is None else source.counting_enabled,
        modes=(("line_crossing",) if source is None else tuple(source.counting_modes)),
        classes=classes,
        lines=_camera_lines(camera, classes),
        zones=_camera_zones(camera, classes),
        lost_track_timeout_seconds=lost_seconds,
        frame_border_margin=0.04 if source is None else source.frame_border_margin,
        frame_inner_margin=0.08 if source is None else source.frame_inner_margin,
    )
    return MultiClassCameraConfig(
        detection=detection,
        tracking=tracking,
        counting=counting,
    )


def _camera_lines(
    camera: CachedCamera | None,
    classes: tuple[ObjectClass, ...],
) -> tuple[ObjectCountingLine, ...]:
    if camera is None:
        return ()
    lines: list[ObjectCountingLine] = []
    if camera.people_intelligence is not None and "person" in classes:
        lines.extend(
            ObjectCountingLine(
                id=line.id,
                start=(line.start.x, line.start.y),
                end=(line.end.x, line.end.y),
                direction_vector=(line.direction_vector.x, line.direction_vector.y),
                positive_direction=line.direction,
                classes=("person",),
            )
            for line in camera.people_intelligence.lines
        )
    if camera.vehicle_intelligence is not None:
        vehicle_classes = tuple(item for item in classes if item != "person")
        lines.extend(
            ObjectCountingLine(
                id=line.id,
                start=(line.start.x, line.start.y),
                end=(line.end.x, line.end.y),
                direction_vector=(line.direction_vector.x, line.direction_vector.y),
                positive_direction=("entry" if line.direction in {"entry", "forward"} else "exit"),
                classes=tuple(
                    item
                    for item in vehicle_classes
                    if not line.allowed_classes or item in line.allowed_classes
                ),
            )
            for line in camera.vehicle_intelligence.lines
        )
    return tuple(lines)


def _camera_zones(
    camera: CachedCamera | None,
    classes: tuple[ObjectClass, ...],
) -> tuple[ObjectCountingZone, ...]:
    if camera is None:
        return ()
    return tuple(
        ObjectCountingZone(
            id=zone.id,
            polygon=zone.normalized_polygon,
            classes=classes,
        )
        for zone in camera.zones
    )


def _object_class(value: str) -> ObjectClass:
    if value not in OBJECT_CLASSES:
        raise ValueError("The Edge configuration contains an unsupported object class.")
    return value
