from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from typing import Literal

from visionguard_edge.config_cache import CachedCamera, CachedZone
from visionguard_edge.detection.contracts import (
    BoundingBox,
    Detection,
    TrackedObjectState,
    ZoneEvent,
)
from visionguard_edge.detection.processing import compute_iou
from visionguard_edge.detection.rules import get_bottom_center, is_point_in_polygon

Point = tuple[float, float]
CrossingDirection = Literal["entry", "exit"]


@dataclass(frozen=True, slots=True)
class PerspectiveBand:
    y_min: float
    y_max: float
    min_width: float
    min_height: float

    def contains(self, box: BoundingBox) -> bool:
        _, bottom_y = get_bottom_center(box)
        return self.y_min <= bottom_y <= self.y_max


@dataclass(frozen=True, slots=True)
class PersonDetectionFilterConfig:
    confidence_threshold: float = 0.45
    minimum_width: float = 0.01
    minimum_height: float = 0.02
    minimum_area: float = 0.0002
    edge_tolerance: float = 0.0
    detection_region: list[dict[str, float]] | None = None
    ignore_polygons: tuple[list[dict[str, float]], ...] = ()
    perspective_bands: tuple[PerspectiveBand, ...] = ()


@dataclass(frozen=True, slots=True)
class TrackerQualityConfig:
    duplicate_iou_threshold: float = 0.85
    minimum_track_confidence: float = 0.20
    maximum_lost_seconds: float = 2.0


@dataclass(frozen=True, slots=True)
class DirectionalLineConfig:
    id: str
    direction: CrossingDirection
    start: Point
    end: Point
    direction_vector: Point
    minimum_track_age_seconds: float = 0.5
    minimum_movement_distance: float = 0.03
    debounce_seconds: float = 1.0
    cooldown_seconds: float = 10.0
    occlusion_tolerance_seconds: float = 2.0
    duplicate_spatial_tolerance: float = 0.06


@dataclass(frozen=True, slots=True)
class PeopleIntelligenceConfig:
    detection: PersonDetectionFilterConfig = field(default_factory=PersonDetectionFilterConfig)
    tracker: TrackerQualityConfig = field(default_factory=TrackerQualityConfig)
    lines: tuple[DirectionalLineConfig, ...] = ()
    initial_occupancy: int = 0


@dataclass(frozen=True, slots=True)
class CountedCrossing:
    line_id: str
    direction: CrossingDirection
    track_id: int
    occurred_at: float
    point: Point


@dataclass(frozen=True, slots=True)
class PeopleSnapshot:
    camera_id: uuid.UUID
    observed_at: float
    visible_person_count: int
    active_anonymous_track_count: int
    zone_visible_counts: dict[str, int]
    entries: int
    exits: int
    estimated_occupancy: int
    crossings: tuple[CountedCrossing, ...]


@dataclass(slots=True)
class _TrackLineState:
    last_point: Point
    last_seen: float
    first_seen: float
    last_side_by_line: dict[str, float] = field(default_factory=dict)
    last_crossing_by_line: dict[str, float] = field(default_factory=dict)


@dataclass(slots=True)
class _RecentCrossing:
    timestamp: float
    point: Point
    direction: CrossingDirection


def camera_people_config(
    camera: CachedCamera | None,
    *,
    default_confidence: float,
    default_detection: PersonDetectionFilterConfig | None = None,
    default_tracker: TrackerQualityConfig | None = None,
) -> PeopleIntelligenceConfig:
    base_detection = default_detection or PersonDetectionFilterConfig(
        confidence_threshold=default_confidence
    )
    base_tracker = default_tracker or TrackerQualityConfig()
    if camera is None or camera.people_intelligence is None:
        return PeopleIntelligenceConfig(detection=base_detection, tracker=base_tracker)

    source = camera.people_intelligence
    bands = tuple(
        PerspectiveBand(
            y_min=band.y_min,
            y_max=band.y_max,
            min_width=band.min_width,
            min_height=band.min_height,
        )
        for band in source.perspective_bands
    )
    lines = tuple(
        DirectionalLineConfig(
            id=line.id,
            direction=line.direction,
            start=(line.start.x, line.start.y),
            end=(line.end.x, line.end.y),
            direction_vector=(line.direction_vector.x, line.direction_vector.y),
            minimum_track_age_seconds=line.minimum_track_age_seconds,
            minimum_movement_distance=line.minimum_movement_distance,
            debounce_seconds=line.debounce_seconds,
            cooldown_seconds=line.cooldown_seconds,
            occlusion_tolerance_seconds=line.occlusion_tolerance_seconds,
            duplicate_spatial_tolerance=line.duplicate_spatial_tolerance,
        )
        for line in source.lines
    )
    detection = PersonDetectionFilterConfig(
        confidence_threshold=source.confidence_threshold or default_confidence,
        minimum_width=source.minimum_person_width or base_detection.minimum_width,
        minimum_height=source.minimum_person_height or base_detection.minimum_height,
        minimum_area=source.minimum_person_area or base_detection.minimum_area,
        detection_region=source.detection_region,
        ignore_polygons=tuple(source.ignore_polygons),
        perspective_bands=bands,
    )
    tracker = TrackerQualityConfig(
        duplicate_iou_threshold=(
            source.duplicate_iou_threshold or base_tracker.duplicate_iou_threshold
        ),
        minimum_track_confidence=(
            source.minimum_track_confidence or base_tracker.minimum_track_confidence
        ),
        maximum_lost_seconds=source.maximum_lost_seconds or base_tracker.maximum_lost_seconds,
    )
    return PeopleIntelligenceConfig(
        detection=detection,
        tracker=tracker,
        lines=lines,
        initial_occupancy=source.initial_occupancy,
    )


def filter_person_detections(
    detections: tuple[Detection, ...], config: PersonDetectionFilterConfig
) -> tuple[Detection, ...]:
    kept: list[Detection] = []
    for detection in detections:
        if detection.class_name != "person":
            continue
        if detection.confidence < config.confidence_threshold:
            continue
        box = clipped_box(detection.bounding_box)
        if not _box_has_minimum_size(box, config):
            continue
        foot = get_bottom_center(box)
        if config.detection_region and not is_point_in_polygon(foot, config.detection_region):
            continue
        if any(is_point_in_polygon(foot, polygon) for polygon in config.ignore_polygons):
            continue
        kept.append(
            Detection(
                class_id=detection.class_id,
                class_name=detection.class_name,
                confidence=detection.confidence,
                bounding_box=box,
                track_id=detection.track_id,
                attributes=detection.attributes,
                keypoints=detection.keypoints,
                original_model_class=detection.original_model_class,
                camera_id=detection.camera_id,
                centroid=detection.centroid,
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
    return BoundingBox(x1=x1, y1=y1, x2=x2, y2=y2, is_normalized=True)


def suppress_duplicate_tracks(
    tracks: tuple[TrackedObjectState, ...], config: TrackerQualityConfig
) -> tuple[TrackedObjectState, ...]:
    candidates = [
        track
        for track in tracks
        if track.class_name == "person"
        and not track.is_lost
        and track.confidence >= config.minimum_track_confidence
    ]
    ordered = sorted(candidates, key=lambda track: track.confidence, reverse=True)
    kept: list[TrackedObjectState] = []
    for track in ordered:
        duplicate = any(
            compute_iou(_tlbr(track.bounding_box), _tlbr(existing.bounding_box))
            >= config.duplicate_iou_threshold
            for existing in kept
        )
        if not duplicate:
            kept.append(track)
    return tuple(sorted(kept, key=lambda track: track.track_id))


def zone_visible_counts(
    tracks: tuple[TrackedObjectState, ...], zones: list[CachedZone]
) -> dict[str, int]:
    counts = {zone.id: 0 for zone in zones}
    for track in tracks:
        if track.is_lost or track.class_name != "person":
            continue
        foot = get_bottom_center(track.bounding_box)
        for zone in zones:
            if is_point_in_polygon(foot, zone.normalized_polygon):
                counts[zone.id] += 1
    return counts


class PeopleCounter:
    def __init__(self) -> None:
        self._track_state: dict[uuid.UUID, dict[int, _TrackLineState]] = {}
        self._recent_crossings: dict[tuple[uuid.UUID, str], list[_RecentCrossing]] = {}
        self._entries: dict[uuid.UUID, int] = {}
        self._exits: dict[uuid.UUID, int] = {}

    def reset_camera(self, camera_id: uuid.UUID) -> None:
        self._track_state.pop(camera_id, None)
        self._entries.pop(camera_id, None)
        self._exits.pop(camera_id, None)
        for key in list(self._recent_crossings):
            if key[0] == camera_id:
                self._recent_crossings.pop(key, None)

    def update(
        self,
        *,
        camera_id: uuid.UUID,
        tracks: tuple[TrackedObjectState, ...],
        zones: list[CachedZone],
        config: PeopleIntelligenceConfig,
        timestamp: float,
    ) -> PeopleSnapshot:
        active_tracks = suppress_duplicate_tracks(tracks, config.tracker)
        states = self._track_state.setdefault(camera_id, {})
        crossings: list[CountedCrossing] = []

        active_ids = {track.track_id for track in tracks if track.class_name == "person"}
        for track_id, state in list(states.items()):
            if (
                track_id not in active_ids
                and timestamp - state.last_seen > config.tracker.maximum_lost_seconds
            ):
                del states[track_id]

        for track in tracks:
            if track.class_name != "person" or track.is_lost:
                continue
            point = get_bottom_center(track.bounding_box)
            maybe_state = states.get(track.track_id)
            if maybe_state is None:
                maybe_state = _TrackLineState(
                    last_point=point,
                    last_seen=timestamp,
                    first_seen=track.first_seen,
                )
                states[track.track_id] = maybe_state
            state = maybe_state
            for line in config.lines:
                crossing = self._evaluate_line(camera_id, track, point, state, line, timestamp)
                if crossing is not None:
                    crossings.append(crossing)
                    if crossing.direction == "entry":
                        self._entries[camera_id] = self._entries.get(camera_id, 0) + 1
                    else:
                        self._exits[camera_id] = self._exits.get(camera_id, 0) + 1
            state.last_point = point
            state.last_seen = timestamp

        entries = self._entries.get(camera_id, 0)
        exits = self._exits.get(camera_id, 0)
        estimated = max(0, config.initial_occupancy + entries - exits)
        return PeopleSnapshot(
            camera_id=camera_id,
            observed_at=timestamp,
            visible_person_count=len(active_tracks),
            active_anonymous_track_count=len(active_tracks),
            zone_visible_counts=zone_visible_counts(active_tracks, zones),
            entries=entries,
            exits=exits,
            estimated_occupancy=estimated,
            crossings=tuple(crossings),
        )

    def crossing_events(self, snapshot: PeopleSnapshot, confidence: float = 1.0) -> list[ZoneEvent]:
        events: list[ZoneEvent] = []
        for crossing in snapshot.crossings:
            edge_event_id = (
                f"det:{snapshot.camera_id}:line:{crossing.line_id}:"
                f"{crossing.direction}:{int(crossing.occurred_at)}"
            )
            events.append(
                ZoneEvent(
                    edge_event_id=edge_event_id,
                    camera_id=snapshot.camera_id,
                    zone_id=None,
                    event_type="boundary_crossing",
                    confidence=confidence,
                    person_count=1,
                    occurred_at=crossing.occurred_at,
                    detection_boxes=[],
                )
            )
        return events

    def _evaluate_line(
        self,
        camera_id: uuid.UUID,
        track: TrackedObjectState,
        point: Point,
        state: _TrackLineState,
        line: DirectionalLineConfig,
        timestamp: float,
    ) -> CountedCrossing | None:
        side = _signed_line_distance(point, line.start, line.end)
        previous_side = state.last_side_by_line.get(line.id)
        state.last_side_by_line[line.id] = side
        if previous_side is None:
            return None
        if (
            abs(previous_side) < line.minimum_movement_distance / 2
            and abs(side) < line.minimum_movement_distance / 2
        ):
            return None
        if previous_side == 0 or side == 0 or (previous_side > 0) == (side > 0):
            return None
        if timestamp - state.first_seen < line.minimum_track_age_seconds:
            return None
        movement = (point[0] - state.last_point[0], point[1] - state.last_point[1])
        perpendicular_move = abs(side - previous_side)
        if perpendicular_move < line.minimum_movement_distance:
            return None
        if _dot(_normalize(line.direction_vector), movement) <= 0:
            return None
        last_crossing = state.last_crossing_by_line.get(line.id)
        if last_crossing is not None and timestamp - last_crossing < line.cooldown_seconds:
            return None
        if self._recent_duplicate(camera_id, line, point, timestamp):
            return None
        state.last_crossing_by_line[line.id] = timestamp
        self._remember_crossing(camera_id, line, point, timestamp)
        return CountedCrossing(
            line_id=line.id,
            direction=line.direction,
            track_id=track.track_id,
            occurred_at=timestamp,
            point=point,
        )

    def _recent_duplicate(
        self, camera_id: uuid.UUID, line: DirectionalLineConfig, point: Point, timestamp: float
    ) -> bool:
        key = (camera_id, line.id)
        recent = self._recent_crossings.get(key, [])
        self._recent_crossings[key] = [
            item for item in recent if timestamp - item.timestamp <= line.cooldown_seconds
        ]
        return any(
            item.direction == line.direction
            and _distance(item.point, point) <= line.duplicate_spatial_tolerance
            for item in self._recent_crossings[key]
        )

    def _remember_crossing(
        self, camera_id: uuid.UUID, line: DirectionalLineConfig, point: Point, timestamp: float
    ) -> None:
        self._recent_crossings.setdefault((camera_id, line.id), []).append(
            _RecentCrossing(timestamp=timestamp, point=point, direction=line.direction)
        )


def _box_has_minimum_size(box: BoundingBox, config: PersonDetectionFilterConfig) -> bool:
    width = box.x2 - box.x1
    height = box.y2 - box.y1
    minimum_width = config.minimum_width
    minimum_height = config.minimum_height
    for band in config.perspective_bands:
        if band.contains(box):
            minimum_width = band.min_width
            minimum_height = band.min_height
            break
    return (
        width >= minimum_width
        and height >= minimum_height
        and width * height >= config.minimum_area
    )


def _signed_line_distance(point: Point, start: Point, end: Point) -> float:
    line = (end[0] - start[0], end[1] - start[1])
    length = max((_dot(line, line)) ** 0.5, 1e-9)
    return float(((point[0] - start[0]) * line[1] - (point[1] - start[1]) * line[0]) / length)


def _dot(left: Point, right: Point) -> float:
    return left[0] * right[0] + left[1] * right[1]


def _normalize(vector: Point) -> Point:
    length = max((_dot(vector, vector)) ** 0.5, 1e-9)
    return vector[0] / length, vector[1] / length


def _distance(left: Point, right: Point) -> float:
    return float(((left[0] - right[0]) ** 2 + (left[1] - right[1]) ** 2) ** 0.5)


def _tlbr(box: BoundingBox) -> tuple[float, float, float, float]:
    return box.x1, box.y1, box.x2, box.y2
