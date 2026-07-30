from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from typing import Literal

from visionguard_edge.detection.contracts import TrackedObjectState
from visionguard_edge.detection.multiclass import (
    OBJECT_CLASSES,
    ObjectClass,
    bottom_center,
)
from visionguard_edge.detection.rules import is_point_in_polygon

Point = tuple[float, float]
CountingMode = Literal["frame_entry", "line_crossing", "zone_entry"]
CountEventKind = Literal[
    "frame_entry",
    "line_entry",
    "line_exit",
    "zone_entry",
    "zone_exit",
]


@dataclass(frozen=True, slots=True)
class ObjectCountingLine:
    id: str
    start: Point
    end: Point
    direction_vector: Point
    positive_direction: Literal["entry", "exit"] = "entry"
    classes: tuple[ObjectClass, ...] = OBJECT_CLASSES
    minimum_movement: float = 0.01
    hysteresis: float = 0.005


@dataclass(frozen=True, slots=True)
class ObjectCountingZone:
    id: str
    polygon: list[dict[str, float]]
    classes: tuple[ObjectClass, ...] = OBJECT_CLASSES


@dataclass(frozen=True, slots=True)
class MultiClassCountingConfig:
    enabled: bool = False
    modes: tuple[CountingMode, ...] = ("line_crossing",)
    classes: tuple[ObjectClass, ...] = OBJECT_CLASSES
    lines: tuple[ObjectCountingLine, ...] = ()
    zones: tuple[ObjectCountingZone, ...] = ()
    lost_track_timeout_seconds: float = 2.0
    frame_border_margin: float = 0.04
    frame_inner_margin: float = 0.08

    def __post_init__(self) -> None:
        if any(item not in OBJECT_CLASSES for item in self.classes):
            raise ValueError("The counting configuration contains an unknown class.")
        if self.lost_track_timeout_seconds < 0:
            raise ValueError("The lost-track timeout cannot be negative.")
        if not 0.0 <= self.frame_border_margin < 0.5:
            raise ValueError("The frame border margin must be normalized.")
        if not self.frame_border_margin < self.frame_inner_margin < 0.5:
            raise ValueError("The inner frame margin must exceed the border margin.")


@dataclass(frozen=True, slots=True)
class CountAction:
    camera_id: uuid.UUID
    visit_id: str
    local_track_id: int
    object_class: ObjectClass
    original_model_class: str
    event_kind: CountEventKind
    occurred_at: float
    confidence: float
    line_id: str | None = None
    zone_id: str | None = None
    direction: Literal["entry", "exit"] | None = None


@dataclass(frozen=True, slots=True)
class MultiClassCountSnapshot:
    camera_id: uuid.UUID
    observed_at: float
    visible_now: dict[str, int]
    cumulative_unique: dict[str, int]
    entered: dict[str, int]
    exited: dict[str, int]
    zone_visible_now: dict[str, dict[str, int]]
    active_visit_count: int
    actions: tuple[CountAction, ...]

    @property
    def visible_total(self) -> int:
        return sum(self.visible_now.values())

    @property
    def cumulative_unique_total(self) -> int:
        return sum(self.cumulative_unique.values())


@dataclass(slots=True)
class _VisitState:
    visit_id: str
    object_class: ObjectClass
    original_model_class: str
    first_seen: float
    last_seen: float
    first_point: Point
    last_point: Point
    started_at_border: bool
    frame_entry_counted: bool = False
    last_side_by_line: dict[str, float] = field(default_factory=dict)
    counted_lines: set[tuple[str, str]] = field(default_factory=set)
    inside_zones: set[str] = field(default_factory=set)
    counted_zones: set[str] = field(default_factory=set)


@dataclass(slots=True)
class _CameraCountState:
    visits: dict[int, _VisitState] = field(default_factory=dict)
    cumulative_unique: dict[str, int] = field(default_factory=dict)
    entered: dict[str, int] = field(default_factory=dict)
    exited: dict[str, int] = field(default_factory=dict)


class MultiCameraObjectCounter:
    """In-memory Gate 17.1 counter with strict per-camera state isolation."""

    def __init__(self) -> None:
        self._cameras: dict[uuid.UUID, _CameraCountState] = {}

    def reset_camera(self, camera_id: uuid.UUID) -> None:
        self._cameras.pop(camera_id, None)

    def update(
        self,
        *,
        camera_id: uuid.UUID,
        tracks: tuple[TrackedObjectState, ...],
        config: MultiClassCountingConfig,
        timestamp: float,
    ) -> MultiClassCountSnapshot:
        state = self._cameras.setdefault(camera_id, _CameraCountState())
        if not config.enabled:
            return self._snapshot(camera_id, timestamp, (), config, state, ())

        active = tuple(
            track
            for track in tracks
            if track.confirmed
            and not track.is_lost
            and track.class_name in config.classes
            and (track.camera_id is None or track.camera_id == camera_id)
        )
        active_ids = {track.track_id for track in tracks}
        for track_id, expiring_visit in list(state.visits.items()):
            if (
                track_id not in active_ids
                and timestamp - expiring_visit.last_seen > config.lost_track_timeout_seconds
            ):
                state.visits.pop(track_id, None)

        actions: list[CountAction] = []
        for track in active:
            object_class = _object_class(track.class_name)
            point = bottom_center(track.bounding_box)
            visit = state.visits.get(track.track_id)
            if visit is None:
                visit = _VisitState(
                    visit_id=str(uuid.uuid4()),
                    object_class=object_class,
                    original_model_class=track.original_model_class or track.class_name,
                    first_seen=track.first_seen,
                    last_seen=timestamp,
                    first_point=point,
                    last_point=point,
                    started_at_border=_at_frame_border(point, config.frame_border_margin),
                )
                state.visits[track.track_id] = visit
                _increment(state.cumulative_unique, object_class)
                self._initialize_zones(visit, point, config)

            if "frame_entry" in config.modes:
                action = self._frame_entry(camera_id, track, visit, point, config, timestamp)
                if action is not None:
                    actions.append(action)
                    _increment(state.entered, object_class)
            if "line_crossing" in config.modes:
                action = self._line_crossing(camera_id, track, visit, point, config, timestamp)
                if action is not None:
                    actions.append(action)
                    _increment(
                        state.entered if action.direction == "entry" else state.exited,
                        object_class,
                    )
            if "zone_entry" in config.modes:
                zone_actions = self._zone_entries(camera_id, track, visit, point, config, timestamp)
                actions.extend(zone_actions)
                for action in zone_actions:
                    _increment(
                        state.entered if action.event_kind == "zone_entry" else state.exited,
                        object_class,
                    )
            visit.last_point = point
            visit.last_seen = timestamp

        return self._snapshot(camera_id, timestamp, active, config, state, tuple(actions))

    @staticmethod
    def _initialize_zones(
        visit: _VisitState,
        point: Point,
        config: MultiClassCountingConfig,
    ) -> None:
        visit.inside_zones = {
            zone.id
            for zone in config.zones
            if visit.object_class in zone.classes and is_point_in_polygon(point, zone.polygon)
        }

    @staticmethod
    def _frame_entry(
        camera_id: uuid.UUID,
        track: TrackedObjectState,
        visit: _VisitState,
        point: Point,
        config: MultiClassCountingConfig,
        timestamp: float,
    ) -> CountAction | None:
        if (
            visit.frame_entry_counted
            or not visit.started_at_border
            or not _inside_frame(point, config.frame_inner_margin)
        ):
            return None
        visit.frame_entry_counted = True
        return _action(camera_id, track, visit, "frame_entry", timestamp, direction="entry")

    @staticmethod
    def _line_crossing(
        camera_id: uuid.UUID,
        track: TrackedObjectState,
        visit: _VisitState,
        point: Point,
        config: MultiClassCountingConfig,
        timestamp: float,
    ) -> CountAction | None:
        side_epsilon = 1e-9
        for line in config.lines:
            if visit.object_class not in line.classes:
                continue
            side = _signed_distance(point, line.start, line.end)
            previous = visit.last_side_by_line.get(line.id)
            if abs(side) >= max(side_epsilon, line.hysteresis):
                visit.last_side_by_line[line.id] = side
            if previous is None or abs(side) < max(side_epsilon, line.hysteresis):
                continue
            if (previous > 0) == (side > 0):
                continue
            if not _segments_intersect(visit.last_point, point, line.start, line.end):
                continue
            movement = (point[0] - visit.last_point[0], point[1] - visit.last_point[1])
            if _length(movement) < line.minimum_movement:
                continue
            positive = _dot(_normalize(line.direction_vector), movement) > 0
            direction: Literal["entry", "exit"] = (
                line.positive_direction
                if positive
                else ("exit" if line.positive_direction == "entry" else "entry")
            )
            counted_key = (line.id, direction)
            if counted_key in visit.counted_lines:
                continue
            visit.counted_lines.add(counted_key)
            return _action(
                camera_id,
                track,
                visit,
                "line_entry" if direction == "entry" else "line_exit",
                timestamp,
                line_id=line.id,
                direction=direction,
            )
        return None

    @staticmethod
    def _zone_entries(
        camera_id: uuid.UUID,
        track: TrackedObjectState,
        visit: _VisitState,
        point: Point,
        config: MultiClassCountingConfig,
        timestamp: float,
    ) -> list[CountAction]:
        actions: list[CountAction] = []
        for zone in config.zones:
            if visit.object_class not in zone.classes:
                continue
            inside = is_point_in_polygon(point, zone.polygon)
            was_inside = zone.id in visit.inside_zones
            if inside:
                visit.inside_zones.add(zone.id)
            else:
                visit.inside_zones.discard(zone.id)
            if inside and not was_inside and zone.id not in visit.counted_zones:
                visit.counted_zones.add(zone.id)
                actions.append(
                    _action(
                        camera_id,
                        track,
                        visit,
                        "zone_entry",
                        timestamp,
                        zone_id=zone.id,
                        direction="entry",
                    )
                )
        return actions

    @staticmethod
    def _snapshot(
        camera_id: uuid.UUID,
        timestamp: float,
        active: tuple[TrackedObjectState, ...],
        config: MultiClassCountingConfig,
        state: _CameraCountState,
        actions: tuple[CountAction, ...],
    ) -> MultiClassCountSnapshot:
        visible = _empty_counts()
        zone_visible = {zone.id: _empty_counts() for zone in config.zones}
        for track in active:
            object_class = _object_class(track.class_name)
            _increment(visible, object_class)
            point = bottom_center(track.bounding_box)
            for zone in config.zones:
                if object_class in zone.classes and is_point_in_polygon(point, zone.polygon):
                    _increment(zone_visible[zone.id], object_class)
        return MultiClassCountSnapshot(
            camera_id=camera_id,
            observed_at=timestamp,
            visible_now=visible,
            cumulative_unique=_with_zeros(state.cumulative_unique),
            entered=_with_zeros(state.entered),
            exited=_with_zeros(state.exited),
            zone_visible_now=zone_visible,
            active_visit_count=len(active),
            actions=actions,
        )


def _action(
    camera_id: uuid.UUID,
    track: TrackedObjectState,
    visit: _VisitState,
    event_kind: CountEventKind,
    timestamp: float,
    *,
    line_id: str | None = None,
    zone_id: str | None = None,
    direction: Literal["entry", "exit"] | None = None,
) -> CountAction:
    return CountAction(
        camera_id=camera_id,
        visit_id=visit.visit_id,
        local_track_id=track.track_id,
        object_class=visit.object_class,
        original_model_class=visit.original_model_class,
        event_kind=event_kind,
        occurred_at=timestamp,
        confidence=track.confidence,
        line_id=line_id,
        zone_id=zone_id,
        direction=direction,
    )


def _empty_counts() -> dict[str, int]:
    return {item: 0 for item in OBJECT_CLASSES}


def _with_zeros(source: dict[str, int]) -> dict[str, int]:
    result = _empty_counts()
    result.update(source)
    return result


def _increment(target: dict[str, int], object_class: ObjectClass) -> None:
    target[object_class] = target.get(object_class, 0) + 1


def _object_class(value: str) -> ObjectClass:
    if value not in OBJECT_CLASSES:
        raise ValueError("Tracked object class is outside the Phase 17 contract.")
    return value


def _at_frame_border(point: Point, margin: float) -> bool:
    return (
        point[0] <= margin
        or point[0] >= 1.0 - margin
        or point[1] <= margin
        or point[1] >= 1.0 - margin
    )


def _inside_frame(point: Point, margin: float) -> bool:
    return margin <= point[0] <= 1.0 - margin and margin <= point[1] <= 1.0 - margin


def _signed_distance(point: Point, start: Point, end: Point) -> float:
    line = (end[0] - start[0], end[1] - start[1])
    return _cross(line, (point[0] - start[0], point[1] - start[1]))


def _segments_intersect(a: Point, b: Point, c: Point, d: Point) -> bool:
    return (
        _orientation(a, b, c) * _orientation(a, b, d) <= 0
        and _orientation(c, d, a) * _orientation(c, d, b) <= 0
    )


def _orientation(a: Point, b: Point, c: Point) -> float:
    return _cross((b[0] - a[0], b[1] - a[1]), (c[0] - a[0], c[1] - a[1]))


def _cross(left: Point, right: Point) -> float:
    return left[0] * right[1] - left[1] * right[0]


def _dot(left: Point, right: Point) -> float:
    return left[0] * right[0] + left[1] * right[1]


def _length(vector: Point) -> float:
    return float((_dot(vector, vector)) ** 0.5)


def _normalize(vector: Point) -> Point:
    length = max(_length(vector), 1e-9)
    return vector[0] / length, vector[1] / length
