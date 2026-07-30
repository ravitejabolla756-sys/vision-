from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Literal

from visionguard_edge.config_cache import CachedCamera, CachedZone
from visionguard_edge.detection.contracts import (
    BoundingBox,
    Detection,
    TrackedObjectState,
    ZoneEvent,
)
from visionguard_edge.detection.processing import compute_iou
from visionguard_edge.detection.rules import is_point_in_polygon

VehicleClass = Literal["bicycle", "motorcycle", "car", "bus", "truck"]
VehicleDirection = Literal["entry", "exit", "forward", "reverse"]
Point = tuple[float, float]

COCO_VEHICLE_CLASS_IDS: dict[int, VehicleClass] = {
    1: "bicycle",
    2: "car",
    3: "motorcycle",
    5: "bus",
    7: "truck",
}
VEHICLE_CLASSES: tuple[VehicleClass, ...] = (
    "bicycle",
    "motorcycle",
    "car",
    "bus",
    "truck",
)
TRAFFIC_ZONE_TYPES = {
    "road_lane",
    "entry_gate",
    "exit_gate",
    "parking_zone",
    "no_stop",
    "restricted_vehicle",
}


@dataclass(frozen=True, slots=True)
class VehicleDetectionFilterConfig:
    confidence_threshold: float = 0.35
    allowed_classes: tuple[VehicleClass, ...] = VEHICLE_CLASSES
    minimum_width: float = 0.015
    minimum_height: float = 0.015
    minimum_area: float = 0.0002
    detection_region: list[dict[str, float]] | None = None
    ignore_polygons: tuple[list[dict[str, float]], ...] = ()


@dataclass(frozen=True, slots=True)
class VehicleTrackerQualityConfig:
    duplicate_iou_threshold: float = 0.82
    minimum_track_confidence: float = 0.15
    maximum_lost_seconds: float = 3.0


@dataclass(frozen=True, slots=True)
class VehicleLineConfig:
    id: str
    direction: VehicleDirection
    start: Point
    end: Point
    direction_vector: Point
    allowed_classes: tuple[VehicleClass, ...] = VEHICLE_CLASSES
    minimum_track_age_seconds: float = 0.2
    minimum_movement_distance: float = 0.04
    cooldown_seconds: float = 5.0
    duplicate_spatial_tolerance: float = 0.06


@dataclass(frozen=True, slots=True)
class VehicleEventConfig:
    bucket_seconds: int = 3600
    count_threshold: int | None = None
    count_persistence_seconds: float = 5.0
    count_cooldown_seconds: float = 60.0
    stopped_duration_seconds: float = 10.0
    stopped_speed_threshold: float = 0.004
    stopped_cooldown_seconds: float = 60.0
    parking_occupancy_threshold: int | None = None
    parking_persistence_seconds: float = 5.0
    parking_cooldown_seconds: float = 60.0
    congestion_threshold: int | None = None
    congestion_persistence_seconds: float = 10.0
    congestion_cooldown_seconds: float = 60.0
    restricted_cooldown_seconds: float = 60.0


@dataclass(frozen=True, slots=True)
class VehicleIntelligenceConfig:
    detection: VehicleDetectionFilterConfig = field(default_factory=VehicleDetectionFilterConfig)
    tracker: VehicleTrackerQualityConfig = field(default_factory=VehicleTrackerQualityConfig)
    lines: tuple[VehicleLineConfig, ...] = ()
    events: VehicleEventConfig = field(default_factory=VehicleEventConfig)
    initial_parked_occupancy: int = 0


@dataclass(frozen=True, slots=True)
class VehicleCrossing:
    line_id: str
    direction: VehicleDirection
    vehicle_class: VehicleClass
    track_id: int
    occurred_at: float
    point: Point
    counted: bool


@dataclass(frozen=True, slots=True)
class VehicleSnapshot:
    camera_id: uuid.UUID
    observed_at: float
    bucket_start: float
    visible_by_class: dict[str, int]
    currently_visible: int
    active_anonymous_track_count: int
    unique_local_tracks_by_class: dict[str, int]
    zone_visible_counts: dict[str, dict[str, int]]
    line_counts_by_class_direction: dict[str, dict[str, int]]
    estimated_parked_occupancy: int
    crossings: tuple[VehicleCrossing, ...]
    events: tuple[ZoneEvent, ...]


@dataclass(slots=True)
class _VehicleTrackState:
    first_seen: float
    last_seen: float
    last_point: Point
    last_side_by_line: dict[str, float] = field(default_factory=dict)
    last_crossing_by_line: dict[str, float] = field(default_factory=dict)
    stationary_since: float | None = None
    last_stopped_event_at: float | None = None


@dataclass(slots=True)
class _RecentCrossing:
    timestamp: float
    point: Point
    direction: VehicleDirection
    vehicle_class: VehicleClass


@dataclass(slots=True)
class _PersistentZoneState:
    first_met_at: float | None = None
    last_event_at: float | None = None


def parse_vehicle_classes(
    value: str | tuple[str, ...] | list[str] | None,
) -> tuple[VehicleClass, ...]:
    if value is None:
        return VEHICLE_CLASSES
    raw_items = value.split(",") if isinstance(value, str) else list(value)
    parsed: list[VehicleClass] = []
    for item in raw_items:
        normalized = item.strip().lower().replace(" ", "_")
        if normalized in VEHICLE_CLASSES and normalized not in parsed:
            parsed.append(normalized)
    return tuple(parsed) or VEHICLE_CLASSES


def camera_vehicle_config(
    camera: CachedCamera | None,
    *,
    default_confidence: float,
    default_allowed_classes: tuple[VehicleClass, ...],
    default_detection: VehicleDetectionFilterConfig | None = None,
    default_tracker: VehicleTrackerQualityConfig | None = None,
) -> VehicleIntelligenceConfig:
    base_detection = default_detection or VehicleDetectionFilterConfig(
        confidence_threshold=default_confidence,
        allowed_classes=default_allowed_classes,
    )
    base_tracker = default_tracker or VehicleTrackerQualityConfig()
    if camera is None or camera.vehicle_intelligence is None:
        return VehicleIntelligenceConfig(detection=base_detection, tracker=base_tracker)

    source = camera.vehicle_intelligence
    allowed = parse_vehicle_classes(source.allowed_classes) or default_allowed_classes
    lines = tuple(
        VehicleLineConfig(
            id=line.id,
            direction=line.direction,
            start=(line.start.x, line.start.y),
            end=(line.end.x, line.end.y),
            direction_vector=(line.direction_vector.x, line.direction_vector.y),
            allowed_classes=parse_vehicle_classes(line.allowed_classes),
            minimum_track_age_seconds=line.minimum_track_age_seconds,
            minimum_movement_distance=line.minimum_movement_distance,
            cooldown_seconds=line.cooldown_seconds,
            duplicate_spatial_tolerance=line.duplicate_spatial_tolerance,
        )
        for line in source.lines
    )
    detection = VehicleDetectionFilterConfig(
        confidence_threshold=source.confidence_threshold or default_confidence,
        allowed_classes=allowed,
        minimum_width=source.minimum_vehicle_width or base_detection.minimum_width,
        minimum_height=source.minimum_vehicle_height or base_detection.minimum_height,
        minimum_area=source.minimum_vehicle_area or base_detection.minimum_area,
        detection_region=source.detection_region,
        ignore_polygons=tuple(source.ignore_polygons),
    )
    tracker = VehicleTrackerQualityConfig(
        duplicate_iou_threshold=(
            source.duplicate_iou_threshold or base_tracker.duplicate_iou_threshold
        ),
        minimum_track_confidence=(
            source.minimum_track_confidence or base_tracker.minimum_track_confidence
        ),
        maximum_lost_seconds=source.maximum_lost_seconds or base_tracker.maximum_lost_seconds,
    )
    events = VehicleEventConfig(
        bucket_seconds=source.bucket_seconds,
        count_threshold=source.count_threshold,
        count_persistence_seconds=source.count_persistence_seconds,
        count_cooldown_seconds=source.count_cooldown_seconds,
        stopped_duration_seconds=source.stopped_duration_seconds,
        stopped_speed_threshold=source.stopped_speed_threshold,
        stopped_cooldown_seconds=source.stopped_cooldown_seconds,
        parking_occupancy_threshold=source.parking_occupancy_threshold,
        parking_persistence_seconds=source.parking_persistence_seconds,
        parking_cooldown_seconds=source.parking_cooldown_seconds,
        congestion_threshold=source.congestion_threshold,
        congestion_persistence_seconds=source.congestion_persistence_seconds,
        congestion_cooldown_seconds=source.congestion_cooldown_seconds,
        restricted_cooldown_seconds=source.restricted_cooldown_seconds,
    )
    return VehicleIntelligenceConfig(
        detection=detection,
        tracker=tracker,
        lines=lines,
        events=events,
        initial_parked_occupancy=source.initial_parked_occupancy,
    )


def filter_vehicle_detections(
    detections: tuple[Detection, ...], config: VehicleDetectionFilterConfig
) -> tuple[Detection, ...]:
    allowed = set(config.allowed_classes)
    kept: list[Detection] = []
    for detection in detections:
        class_name = _standard_vehicle_name(detection.class_id, detection.class_name)
        if class_name is None or class_name not in allowed:
            continue
        if detection.confidence < config.confidence_threshold:
            continue
        box = _clipped_box(detection.bounding_box)
        if not _has_minimum_size(box, config):
            continue
        center = _box_center(box)
        if config.detection_region and not is_point_in_polygon(center, config.detection_region):
            continue
        if any(is_point_in_polygon(center, polygon) for polygon in config.ignore_polygons):
            continue
        kept.append(
            Detection(
                class_id=detection.class_id,
                class_name=class_name,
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


def suppress_duplicate_vehicle_tracks(
    tracks: tuple[TrackedObjectState, ...], config: VehicleTrackerQualityConfig
) -> tuple[TrackedObjectState, ...]:
    candidates = [
        track
        for track in tracks
        if track.class_name in VEHICLE_CLASSES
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


class VehicleCounter:
    def __init__(self) -> None:
        self._track_state: dict[uuid.UUID, dict[int, _VehicleTrackState]] = {}
        self._recent_crossings: dict[tuple[uuid.UUID, str], list[_RecentCrossing]] = {}
        self._line_counts: dict[tuple[uuid.UUID, str, str, str, int], int] = {}
        self._unique_tracks: dict[tuple[uuid.UUID, str, int], set[int]] = {}
        self._parking_entries: dict[uuid.UUID, int] = {}
        self._parking_exits: dict[uuid.UUID, int] = {}
        self._zone_states: dict[tuple[uuid.UUID, str, str], _PersistentZoneState] = {}
        self._restricted_last_event: dict[tuple[uuid.UUID, str], float] = {}

    def reset_camera(self, camera_id: uuid.UUID) -> None:
        self._track_state.pop(camera_id, None)
        self._parking_entries.pop(camera_id, None)
        self._parking_exits.pop(camera_id, None)
        for key in list(self._recent_crossings):
            if key[0] == camera_id:
                self._recent_crossings.pop(key, None)
        for zone_key in list(self._zone_states):
            if zone_key[0] == camera_id:
                self._zone_states.pop(zone_key, None)
        for restricted_key in list(self._restricted_last_event):
            if restricted_key[0] == camera_id:
                self._restricted_last_event.pop(restricted_key, None)
        for count_key in list(self._line_counts):
            if count_key[0] == camera_id:
                self._line_counts.pop(count_key, None)
        for track_key in list(self._unique_tracks):
            if track_key[0] == camera_id:
                self._unique_tracks.pop(track_key, None)

    def update(
        self,
        *,
        camera_id: uuid.UUID,
        tracks: tuple[TrackedObjectState, ...],
        zones: list[CachedZone],
        config: VehicleIntelligenceConfig,
        timestamp: float,
    ) -> VehicleSnapshot:
        active_tracks = suppress_duplicate_vehicle_tracks(tracks, config.tracker)
        bucket_start = _bucket_start(timestamp, config.events.bucket_seconds)
        states = self._track_state.setdefault(camera_id, {})
        active_ids = {track.track_id for track in tracks if track.class_name in VEHICLE_CLASSES}
        for track_id, expired_state in list(states.items()):
            if (
                track_id not in active_ids
                and timestamp - expired_state.last_seen > config.tracker.maximum_lost_seconds
            ):
                del states[track_id]

        crossings: list[VehicleCrossing] = []
        events: list[ZoneEvent] = []
        for track in tracks:
            if track.class_name not in VEHICLE_CLASSES or track.is_lost:
                continue
            point = _box_center(track.bounding_box)
            state = states.get(track.track_id)
            if state is None:
                state = _VehicleTrackState(
                    first_seen=track.first_seen,
                    last_seen=timestamp,
                    last_point=point,
                )
                states[track.track_id] = state
            self._update_stationary_state(camera_id, track, state, zones, config, timestamp, events)
            for line in config.lines:
                crossing = self._evaluate_line(camera_id, track, point, state, line, timestamp)
                if crossing is None:
                    continue
                crossings.append(crossing)
                if crossing.counted:
                    count_key = (
                        camera_id,
                        line.id,
                        crossing.vehicle_class,
                        crossing.direction,
                        int(bucket_start),
                    )
                    self._line_counts[count_key] = self._line_counts.get(count_key, 0) + 1
                    if crossing.direction in {"entry", "forward"}:
                        self._parking_entries[camera_id] = (
                            self._parking_entries.get(camera_id, 0) + 1
                        )
                    elif crossing.direction == "exit":
                        self._parking_exits[camera_id] = self._parking_exits.get(camera_id, 0) + 1
                    events.append(self._crossing_event(camera_id, crossing, bucket_start))
                else:
                    events.append(self._wrong_direction_event(camera_id, crossing))
            state.last_point = point
            state.last_seen = timestamp
            vehicle_class = str(track.class_name)
            self._unique_tracks.setdefault(
                (camera_id, vehicle_class, int(bucket_start)), set()
            ).add(track.track_id)

        visible_by_class = _counts_by_class(active_tracks)
        zone_counts = _zone_visible_counts(active_tracks, zones)
        events.extend(
            self._zone_events(camera_id, zones, zone_counts, active_tracks, config, timestamp)
        )
        line_counts = self._line_counts_for_bucket(camera_id, int(bucket_start))
        estimated_parked = max(
            0,
            config.initial_parked_occupancy
            + self._parking_entries.get(camera_id, 0)
            - self._parking_exits.get(camera_id, 0),
        )
        return VehicleSnapshot(
            camera_id=camera_id,
            observed_at=timestamp,
            bucket_start=bucket_start,
            visible_by_class=visible_by_class,
            currently_visible=sum(visible_by_class.values()),
            active_anonymous_track_count=len(active_tracks),
            unique_local_tracks_by_class=self._unique_counts(camera_id, int(bucket_start)),
            zone_visible_counts=zone_counts,
            line_counts_by_class_direction=line_counts,
            estimated_parked_occupancy=estimated_parked,
            crossings=tuple(crossings),
            events=tuple(events),
        )

    def _evaluate_line(
        self,
        camera_id: uuid.UUID,
        track: TrackedObjectState,
        point: Point,
        state: _VehicleTrackState,
        line: VehicleLineConfig,
        timestamp: float,
    ) -> VehicleCrossing | None:
        vehicle_class = _standard_vehicle_name(track.class_id, track.class_name)
        if vehicle_class is None or vehicle_class not in line.allowed_classes:
            return None
        side = _signed_line_distance(point, line.start, line.end)
        previous_side = state.last_side_by_line.get(line.id)
        state.last_side_by_line[line.id] = side
        if previous_side is None:
            return None
        if previous_side == 0 or side == 0 or (previous_side > 0) == (side > 0):
            return None
        if timestamp - state.first_seen < line.minimum_track_age_seconds:
            return None
        movement = (point[0] - state.last_point[0], point[1] - state.last_point[1])
        if abs(side - previous_side) < line.minimum_movement_distance:
            return None
        dot = _dot(_normalize(line.direction_vector), movement)
        if abs(dot) < line.minimum_movement_distance / 4:
            return None
        counted = dot > 0
        last_crossing = state.last_crossing_by_line.get(line.id)
        if (
            counted
            and last_crossing is not None
            and timestamp - last_crossing < line.cooldown_seconds
        ):
            return None
        if counted and self._recent_duplicate(camera_id, line, vehicle_class, point, timestamp):
            return None
        direction = line.direction if counted else "reverse"
        if counted:
            state.last_crossing_by_line[line.id] = timestamp
            self._remember_crossing(camera_id, line, vehicle_class, point, timestamp)
        return VehicleCrossing(
            line_id=line.id,
            direction=direction,
            vehicle_class=vehicle_class,
            track_id=track.track_id,
            occurred_at=timestamp,
            point=point,
            counted=counted,
        )

    def _update_stationary_state(
        self,
        camera_id: uuid.UUID,
        track: TrackedObjectState,
        state: _VehicleTrackState,
        zones: list[CachedZone],
        config: VehicleIntelligenceConfig,
        timestamp: float,
        events: list[ZoneEvent],
    ) -> None:
        speed = _distance(_box_center(track.bounding_box), state.last_point)
        if speed <= config.events.stopped_speed_threshold:
            state.stationary_since = state.stationary_since or timestamp
        else:
            state.stationary_since = None
        if state.stationary_since is None:
            return
        duration = timestamp - state.stationary_since
        if duration < config.events.stopped_duration_seconds:
            return
        if (
            state.last_stopped_event_at is not None
            and timestamp - state.last_stopped_event_at < config.events.stopped_cooldown_seconds
        ):
            return
        point = _box_center(track.bounding_box)
        no_stop_zone = next(
            (
                zone
                for zone in zones
                if zone.zone_type == "no_stop"
                and is_point_in_polygon(point, zone.normalized_polygon)
            ),
            None,
        )
        if no_stop_zone is None:
            return
        state.last_stopped_event_at = timestamp
        events.append(
            _vehicle_event(
                camera_id=camera_id,
                zone_id=uuid.UUID(no_stop_zone.id),
                event_type="stopped_vehicle_candidate",
                confidence=track.confidence,
                timestamp=timestamp,
                boxes=[track.bounding_box.to_detection_box(track.confidence)],
                metadata={
                    "vehicle_class": track.class_name,
                    "vehicle_count": 1,
                    "duration_seconds": round(duration, 3),
                    "zone_kind": no_stop_zone.zone_type,
                },
            )
        )

    def _zone_events(
        self,
        camera_id: uuid.UUID,
        zones: list[CachedZone],
        zone_counts: dict[str, dict[str, int]],
        tracks: tuple[TrackedObjectState, ...],
        config: VehicleIntelligenceConfig,
        timestamp: float,
    ) -> list[ZoneEvent]:
        events: list[ZoneEvent] = []
        for zone in zones:
            counts = zone_counts.get(zone.id, {})
            total = sum(counts.values())
            if zone.zone_type == "restricted_vehicle" and total > 0:
                key = (camera_id, zone.id)
                last_event_at = self._restricted_last_event.get(key)
                if last_event_at is None or (
                    timestamp - last_event_at >= config.events.restricted_cooldown_seconds
                ):
                    self._restricted_last_event[key] = timestamp
                    events.append(
                        self._aggregate_zone_event(
                            camera_id,
                            zone,
                            "restricted_vehicle_candidate",
                            counts,
                            tracks,
                            timestamp,
                        )
                    )
            if config.events.count_threshold is not None:
                event = self._persistent_zone_event(
                    camera_id,
                    zone,
                    "vehicle_count_threshold",
                    counts,
                    tracks,
                    timestamp,
                    threshold=config.events.count_threshold,
                    persistence=config.events.count_persistence_seconds,
                    cooldown=config.events.count_cooldown_seconds,
                )
                if event is not None:
                    events.append(event)
            if (
                zone.zone_type == "parking_zone"
                and config.events.parking_occupancy_threshold is not None
            ):
                event = self._persistent_zone_event(
                    camera_id,
                    zone,
                    "parking_occupancy",
                    counts,
                    tracks,
                    timestamp,
                    threshold=config.events.parking_occupancy_threshold,
                    persistence=config.events.parking_persistence_seconds,
                    cooldown=config.events.parking_cooldown_seconds,
                )
                if event is not None:
                    events.append(event)
            if zone.zone_type == "road_lane" and config.events.congestion_threshold is not None:
                event = self._persistent_zone_event(
                    camera_id,
                    zone,
                    "congestion_candidate",
                    counts,
                    tracks,
                    timestamp,
                    threshold=config.events.congestion_threshold,
                    persistence=config.events.congestion_persistence_seconds,
                    cooldown=config.events.congestion_cooldown_seconds,
                )
                if event is not None:
                    events.append(event)
        return events

    def _persistent_zone_event(
        self,
        camera_id: uuid.UUID,
        zone: CachedZone,
        event_type: str,
        counts: dict[str, int],
        tracks: tuple[TrackedObjectState, ...],
        timestamp: float,
        *,
        threshold: int,
        persistence: float,
        cooldown: float,
    ) -> ZoneEvent | None:
        total = sum(counts.values())
        key = (camera_id, zone.id, event_type)
        state = self._zone_states.setdefault(key, _PersistentZoneState())
        if total < threshold:
            state.first_met_at = None
            return None
        if state.first_met_at is None:
            state.first_met_at = timestamp
            return None
        if timestamp - state.first_met_at < persistence:
            return None
        if state.last_event_at is not None and timestamp - state.last_event_at < cooldown:
            return None
        state.last_event_at = timestamp
        return self._aggregate_zone_event(camera_id, zone, event_type, counts, tracks, timestamp)

    def _aggregate_zone_event(
        self,
        camera_id: uuid.UUID,
        zone: CachedZone,
        event_type: str,
        counts: dict[str, int],
        tracks: tuple[TrackedObjectState, ...],
        timestamp: float,
    ) -> ZoneEvent:
        zone_uuid = uuid.UUID(zone.id)
        boxes = [track.bounding_box.to_detection_box(track.confidence) for track in tracks[:20]]
        confidence = max((track.confidence for track in tracks), default=0.0)
        return _vehicle_event(
            camera_id=camera_id,
            zone_id=zone_uuid,
            event_type=event_type,
            confidence=confidence,
            timestamp=timestamp,
            boxes=boxes,
            metadata={
                "vehicle_count": sum(counts.values()),
                "vehicle_counts": counts,
                "zone_kind": zone.zone_type,
            },
        )

    def _crossing_event(
        self, camera_id: uuid.UUID, crossing: VehicleCrossing, bucket_start: float
    ) -> ZoneEvent:
        return _vehicle_event(
            camera_id=camera_id,
            zone_id=None,
            event_type="vehicle_count",
            confidence=1.0,
            timestamp=crossing.occurred_at,
            boxes=[],
            metadata={
                "line_id": crossing.line_id,
                "direction": crossing.direction,
                "vehicle_class": crossing.vehicle_class,
                "vehicle_count": 1,
                "bucket_start": _iso(bucket_start),
            },
        )

    def _wrong_direction_event(self, camera_id: uuid.UUID, crossing: VehicleCrossing) -> ZoneEvent:
        return _vehicle_event(
            camera_id=camera_id,
            zone_id=None,
            event_type="wrong_direction_candidate",
            confidence=1.0,
            timestamp=crossing.occurred_at,
            boxes=[],
            metadata={
                "line_id": crossing.line_id,
                "direction": crossing.direction,
                "vehicle_class": crossing.vehicle_class,
                "vehicle_count": 1,
            },
        )

    def _recent_duplicate(
        self,
        camera_id: uuid.UUID,
        line: VehicleLineConfig,
        vehicle_class: VehicleClass,
        point: Point,
        timestamp: float,
    ) -> bool:
        key = (camera_id, line.id)
        recent = self._recent_crossings.get(key, [])
        self._recent_crossings[key] = [
            item for item in recent if timestamp - item.timestamp <= line.cooldown_seconds
        ]
        return any(
            item.direction == line.direction
            and item.vehicle_class == vehicle_class
            and _distance(item.point, point) <= line.duplicate_spatial_tolerance
            for item in self._recent_crossings[key]
        )

    def _remember_crossing(
        self,
        camera_id: uuid.UUID,
        line: VehicleLineConfig,
        vehicle_class: VehicleClass,
        point: Point,
        timestamp: float,
    ) -> None:
        self._recent_crossings.setdefault((camera_id, line.id), []).append(
            _RecentCrossing(
                timestamp=timestamp,
                point=point,
                direction=line.direction,
                vehicle_class=vehicle_class,
            )
        )

    def _line_counts_for_bucket(
        self, camera_id: uuid.UUID, bucket_start: int
    ) -> dict[str, dict[str, int]]:
        result: dict[str, dict[str, int]] = {}
        for (cid, _line_id, vehicle_class, direction, bucket), count in self._line_counts.items():
            if cid == camera_id and bucket == bucket_start:
                result.setdefault(vehicle_class, {})[direction] = (
                    result.setdefault(vehicle_class, {}).get(direction, 0) + count
                )
        return result

    def _unique_counts(self, camera_id: uuid.UUID, bucket_start: int) -> dict[str, int]:
        return {
            vehicle_class: len(track_ids)
            for (cid, vehicle_class, bucket), track_ids in self._unique_tracks.items()
            if cid == camera_id and bucket == bucket_start
        }


def _vehicle_event(
    *,
    camera_id: uuid.UUID,
    zone_id: uuid.UUID | None,
    event_type: str,
    confidence: float,
    timestamp: float,
    boxes: list[dict[str, float]],
    metadata: dict[str, object],
) -> ZoneEvent:
    discriminator = metadata.get("line_id") or metadata.get("zone_kind") or "global"
    edge_event_id = f"det:{camera_id}:vehicle:{event_type}:{discriminator}:{int(timestamp)}"
    return ZoneEvent(
        edge_event_id=edge_event_id,
        camera_id=camera_id,
        zone_id=zone_id,
        event_type=event_type,
        confidence=confidence,
        person_count=None,
        occurred_at=timestamp,
        detection_boxes=boxes,
        metadata=metadata,
    )


def _standard_vehicle_name(class_id: int, class_name: str) -> VehicleClass | None:
    if class_id in COCO_VEHICLE_CLASS_IDS:
        return COCO_VEHICLE_CLASS_IDS[class_id]
    normalized = class_name.strip().lower().replace(" ", "_")
    if normalized == "motorbike":
        normalized = "motorcycle"
    if normalized in VEHICLE_CLASSES:
        return normalized
    return None


def _zone_visible_counts(
    tracks: tuple[TrackedObjectState, ...], zones: list[CachedZone]
) -> dict[str, dict[str, int]]:
    counts: dict[str, dict[str, int]] = {
        zone.id: {vehicle_class: 0 for vehicle_class in VEHICLE_CLASSES}
        for zone in zones
        if zone.zone_type in TRAFFIC_ZONE_TYPES
    }
    for track in tracks:
        if track.is_lost or track.class_name not in VEHICLE_CLASSES:
            continue
        center = _box_center(track.bounding_box)
        for zone in zones:
            if zone.id in counts and is_point_in_polygon(center, zone.normalized_polygon):
                counts[zone.id][track.class_name] += 1
    return counts


def _counts_by_class(tracks: tuple[TrackedObjectState, ...]) -> dict[str, int]:
    counts: dict[str, int] = {vehicle_class: 0 for vehicle_class in VEHICLE_CLASSES}
    for track in tracks:
        if track.class_name in counts:
            counts[track.class_name] += 1
    return counts


def _clipped_box(box: BoundingBox) -> BoundingBox:
    x1 = max(0.0, min(1.0, box.x1))
    y1 = max(0.0, min(1.0, box.y1))
    x2 = max(0.0, min(1.0, box.x2))
    y2 = max(0.0, min(1.0, box.y2))
    x1, x2 = min(x1, x2), max(x1, x2)
    y1, y2 = min(y1, y2), max(y1, y2)
    return BoundingBox(x1=x1, y1=y1, x2=x2, y2=y2, is_normalized=True)


def _has_minimum_size(box: BoundingBox, config: VehicleDetectionFilterConfig) -> bool:
    width = box.x2 - box.x1
    height = box.y2 - box.y1
    return (
        width >= config.minimum_width
        and height >= config.minimum_height
        and width * height >= config.minimum_area
    )


def _box_center(box: BoundingBox) -> Point:
    return ((box.x1 + box.x2) / 2.0, (box.y1 + box.y2) / 2.0)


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


def _bucket_start(timestamp: float, bucket_seconds: int) -> float:
    return float(int(timestamp // bucket_seconds) * bucket_seconds)


def _iso(timestamp: float) -> str:
    return datetime.fromtimestamp(timestamp, UTC).isoformat().replace("+00:00", "Z")
