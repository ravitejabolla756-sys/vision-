"""
Zone rules engine for people intelligence.

Rules are evaluated locally on anonymous tracks only. Track IDs are scoped to an Edge
process/camera and must never be treated as permanent identity.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import TYPE_CHECKING

from visionguard_edge.detection.contracts import BoundingBox, TrackedObjectState, ZoneEvent

if TYPE_CHECKING:
    from visionguard_edge.config_cache import CachedZone


def get_bottom_center(bbox: BoundingBox) -> tuple[float, float]:
    cx = (bbox.x1 + bbox.x2) / 2.0
    cy = bbox.y2
    return cx, cy


def is_point_in_polygon(point: tuple[float, float], polygon: list[dict[str, float]]) -> bool:
    if len(polygon) < 3:
        return False

    x, y = point
    inside = False
    p1 = polygon[0]
    xinters = 0.0

    for index in range(len(polygon) + 1):
        p2 = polygon[index % len(polygon)]
        p1x = p1["x"]
        p1y = p1["y"]
        p2x = p2["x"]
        p2y = p2["y"]
        if y > min(p1y, p2y) and y <= max(p1y, p2y) and x <= max(p1x, p2x):
            if p1y != p2y:
                xinters = (y - p1y) * (p2x - p1x) / (p2y - p1y) + p1x
            if p1x == p2x or x <= xinters:
                inside = not inside
        p1 = p2

    return inside


@dataclass
class TrackHistory:
    track_id: int
    first_seen_in_zone: dict[str, float] = field(default_factory=dict)
    last_seen_in_zone: dict[str, float] = field(default_factory=dict)
    in_zone_currently: set[str] = field(default_factory=set)


@dataclass
class _CrowdState:
    first_met_threshold_at: float | None = None
    last_event_at: float = 0.0
    last_signature: tuple[int, ...] = field(default_factory=tuple)


class ZoneRuleEngine:
    def __init__(self) -> None:
        self._camera_track_histories: dict[uuid.UUID, dict[int, TrackHistory]] = {}
        self._cooldowns: dict[tuple[uuid.UUID, uuid.UUID | None, str], float] = {}
        self._crowd_states: dict[tuple[uuid.UUID, str], _CrowdState] = {}

    def reset_camera(self, camera_id: uuid.UUID) -> None:
        self._camera_track_histories.pop(camera_id, None)
        for key in list(self._cooldowns):
            if key[0] == camera_id:
                self._cooldowns.pop(key, None)
        for crowd_key in list(self._crowd_states):
            if crowd_key[0] == camera_id:
                self._crowd_states.pop(crowd_key, None)

    def evaluate_rules(
        self,
        camera_id: uuid.UUID,
        tracks: tuple[TrackedObjectState, ...],
        zones: list[CachedZone],
        timestamp: float,
        cooldown_seconds: float = 10.0,
        loitering_threshold_seconds: float = 15.0,
        intrusion_min_persistence_frames: int = 3,
    ) -> list[ZoneEvent]:
        del intrusion_min_persistence_frames
        histories = self._camera_track_histories.setdefault(camera_id, {})
        active_tracks = tuple(
            track for track in tracks if track.class_name == "person" and not track.is_lost
        )
        active_ids = {track.track_id for track in active_tracks}
        for track_id, history in list(histories.items()):
            last_seen = max(history.last_seen_in_zone.values(), default=0.0)
            if track_id not in active_ids and timestamp - last_seen > 2.0:
                del histories[track_id]

        zone_tracks: dict[str, list[TrackedObjectState]] = {zone.id: [] for zone in zones}
        for track in active_tracks:
            history = histories.setdefault(track.track_id, TrackHistory(track_id=track.track_id))
            foot_point = get_bottom_center(track.bounding_box)
            for zone in zones:
                inside = is_point_in_polygon(foot_point, zone.normalized_polygon)
                if inside:
                    zone_tracks[zone.id].append(track)
                    history.in_zone_currently.add(zone.id)
                    history.last_seen_in_zone[zone.id] = timestamp
                    history.first_seen_in_zone.setdefault(zone.id, timestamp)
                elif zone.id in history.in_zone_currently:
                    history.in_zone_currently.remove(zone.id)

        events: list[ZoneEvent] = []
        for zone in zones:
            zone_uuid = uuid.UUID(zone.id)
            present = zone_tracks[zone.id]
            if zone.zone_type == "restricted":
                events.extend(
                    self._intrusion_events(
                        camera_id,
                        zone,
                        zone_uuid,
                        present,
                        histories,
                        timestamp,
                        cooldown_seconds,
                    )
                )
            if zone.zone_type == "crowd":
                event = self._crowd_event(camera_id, zone, zone_uuid, present, timestamp)
                if event is not None:
                    events.append(event)
            events.extend(
                self._loitering_events(
                    camera_id,
                    zone,
                    zone_uuid,
                    present,
                    histories,
                    timestamp,
                    loitering_threshold_seconds,
                    cooldown_seconds,
                )
            )
        return events

    def _intrusion_events(
        self,
        camera_id: uuid.UUID,
        zone: CachedZone,
        zone_uuid: uuid.UUID,
        tracks: list[TrackedObjectState],
        histories: dict[int, TrackHistory],
        timestamp: float,
        default_cooldown: float,
    ) -> list[ZoneEvent]:
        if not self._is_schedule_active(zone, timestamp):
            return []
        events: list[ZoneEvent] = []
        min_persistence = zone.intrusion_min_persistence_seconds
        for track in tracks:
            first = histories[track.track_id].first_seen_in_zone.get(zone.id, timestamp)
            if timestamp - first < min_persistence:
                continue
            cooldown = zone.crowd_cooldown_seconds or default_cooldown
            if not self._cooldown_ready(camera_id, zone_uuid, "intrusion", timestamp, cooldown):
                continue
            events.append(
                self._event(
                    camera_id=camera_id,
                    zone_uuid=zone_uuid,
                    event_type="intrusion",
                    confidence=track.confidence,
                    person_count=1,
                    timestamp=timestamp,
                    boxes=[track.bounding_box.to_detection_box(track.confidence)],
                )
            )
            self._mark_cooldown(camera_id, zone_uuid, "intrusion", timestamp)
        return events

    def _crowd_event(
        self,
        camera_id: uuid.UUID,
        zone: CachedZone,
        zone_uuid: uuid.UUID,
        tracks: list[TrackedObjectState],
        timestamp: float,
    ) -> ZoneEvent | None:
        threshold = zone.crowd_threshold or 5
        qualified = [
            track for track in tracks if track.confidence >= zone.crowd_min_track_confidence
        ]
        key = (camera_id, zone.id)
        state = self._crowd_states.setdefault(key, _CrowdState())
        if len(qualified) < threshold:
            state.first_met_threshold_at = None
            state.last_signature = ()
            return None
        if state.first_met_threshold_at is None:
            state.first_met_threshold_at = timestamp
            return None
        if timestamp - state.first_met_threshold_at < zone.crowd_persistence_seconds:
            return None
        signature = tuple(sorted(track.track_id for track in qualified))
        if (
            state.last_event_at > 0
            and timestamp - state.last_event_at < zone.crowd_cooldown_seconds
        ):
            return None
        if signature == state.last_signature and state.last_event_at > 0:
            return None
        state.last_event_at = timestamp
        state.last_signature = signature
        boxes = [track.bounding_box.to_detection_box(track.confidence) for track in qualified]
        return self._event(
            camera_id=camera_id,
            zone_uuid=zone_uuid,
            event_type="crowd",
            confidence=max((track.confidence for track in qualified), default=0.0),
            person_count=len(qualified),
            timestamp=timestamp,
            boxes=boxes,
        )

    def _loitering_events(
        self,
        camera_id: uuid.UUID,
        zone: CachedZone,
        zone_uuid: uuid.UUID,
        tracks: list[TrackedObjectState],
        histories: dict[int, TrackHistory],
        timestamp: float,
        default_threshold: float,
        default_cooldown: float,
    ) -> list[ZoneEvent]:
        threshold = zone.loitering_threshold_seconds or default_threshold
        events: list[ZoneEvent] = []
        for track in tracks:
            first = histories[track.track_id].first_seen_in_zone.get(zone.id, timestamp)
            if timestamp - first < threshold:
                continue
            if not self._cooldown_ready(
                camera_id, zone_uuid, "loitering", timestamp, default_cooldown
            ):
                continue
            events.append(
                self._event(
                    camera_id=camera_id,
                    zone_uuid=zone_uuid,
                    event_type="loitering",
                    confidence=track.confidence,
                    person_count=1,
                    timestamp=timestamp,
                    boxes=[track.bounding_box.to_detection_box(track.confidence)],
                )
            )
            self._mark_cooldown(camera_id, zone_uuid, "loitering", timestamp)
        return events

    def _event(
        self,
        *,
        camera_id: uuid.UUID,
        zone_uuid: uuid.UUID,
        event_type: str,
        confidence: float,
        person_count: int,
        timestamp: float,
        boxes: list[dict[str, float]],
    ) -> ZoneEvent:
        edge_event_id = f"det:{camera_id}:{zone_uuid}:{event_type}:{int(timestamp)}"
        return ZoneEvent(
            edge_event_id=edge_event_id,
            camera_id=camera_id,
            zone_id=zone_uuid,
            event_type=event_type,
            confidence=confidence,
            person_count=person_count,
            occurred_at=timestamp,
            detection_boxes=boxes,
        )

    def _cooldown_ready(
        self,
        camera_id: uuid.UUID,
        zone_uuid: uuid.UUID,
        event_type: str,
        timestamp: float,
        cooldown: float,
    ) -> bool:
        last_event_at = self._cooldowns.get((camera_id, zone_uuid, event_type))
        return last_event_at is None or timestamp - last_event_at >= cooldown

    def _mark_cooldown(
        self, camera_id: uuid.UUID, zone_uuid: uuid.UUID, event_type: str, timestamp: float
    ) -> None:
        self._cooldowns[(camera_id, zone_uuid, event_type)] = timestamp

    def _is_schedule_active(self, zone: CachedZone, timestamp: float) -> bool:
        schedule = zone.schedule_config
        if not schedule:
            return True
        active = schedule.get("active")
        if isinstance(active, bool):
            return active
        mode = schedule.get("mode")
        if mode == "always":
            return True
        if mode == "never":
            return False
        dt = datetime.fromtimestamp(timestamp, tz=UTC)
        if mode == "after_hours":
            return dt.weekday() >= 5 or dt.hour >= 18 or dt.hour <= 6
        return True
