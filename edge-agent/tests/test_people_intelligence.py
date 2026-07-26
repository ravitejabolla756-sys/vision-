from __future__ import annotations

import uuid
from typing import Any

from visionguard_edge.config_cache import CachedZone
from visionguard_edge.detection.contracts import BoundingBox, TrackedObjectState
from visionguard_edge.detection.people import (
    DirectionalLineConfig,
    PeopleCounter,
    PeopleIntelligenceConfig,
    TrackerQualityConfig,
    suppress_duplicate_tracks,
)
from visionguard_edge.detection.rules import ZoneRuleEngine


def _track(
    track_id: int, x1: float, y1: float, x2: float, y2: float, ts: float
) -> TrackedObjectState:
    return TrackedObjectState(
        track_id=track_id,
        bounding_box=BoundingBox(x1, y1, x2, y2),
        confidence=0.9,
        class_id=0,
        class_name="person",
        is_lost=False,
        first_seen=0.0,
        last_seen=ts,
    )


def _lost(track: TrackedObjectState, ts: float) -> TrackedObjectState:
    return TrackedObjectState(
        track_id=track.track_id,
        bounding_box=track.bounding_box,
        confidence=track.confidence,
        class_id=track.class_id,
        class_name=track.class_name,
        is_lost=True,
        first_seen=track.first_seen,
        last_seen=ts,
    )


def _line(direction: str = "entry") -> DirectionalLineConfig:
    return DirectionalLineConfig(
        id="main-door",
        direction=direction,  # type: ignore[arg-type]
        start=(0.5, 0.0),
        end=(0.5, 1.0),
        direction_vector=(1.0, 0.0),
        minimum_track_age_seconds=0.2,
        minimum_movement_distance=0.03,
        cooldown_seconds=10.0,
    )


def _config(*, initial: int = 0) -> PeopleIntelligenceConfig:
    return PeopleIntelligenceConfig(lines=(_line(),), initial_occupancy=initial)


def _zone(zone_type: str = "generic", **extra: Any) -> CachedZone:
    return CachedZone(
        id=str(uuid.uuid4()),
        name="Zone",
        zone_type=zone_type,
        normalized_polygon=[
            {"x": 0.0, "y": 0.0},
            {"x": 0.7, "y": 0.0},
            {"x": 0.7, "y": 0.7},
            {"x": 0.0, "y": 0.7},
        ],
        **extra,
    )


def test_line_crossing_counts_configured_entry_direction() -> None:
    camera_id = uuid.uuid4()
    counter = PeopleCounter()
    counter.update(
        camera_id=camera_id,
        tracks=(_track(1, 0.40, 0.2, 0.46, 0.5, 1.0),),
        zones=[],
        config=_config(),
        timestamp=1.0,
    )

    snapshot = counter.update(
        camera_id=camera_id,
        tracks=(_track(1, 0.54, 0.2, 0.60, 0.5, 2.0),),
        zones=[],
        config=_config(),
        timestamp=2.0,
    )

    assert snapshot.entries == 1
    assert snapshot.exits == 0
    assert snapshot.estimated_occupancy == 1


def test_wrong_direction_is_not_counted_for_entry_line() -> None:
    camera_id = uuid.uuid4()
    counter = PeopleCounter()
    counter.update(
        camera_id=camera_id,
        tracks=(_track(1, 0.54, 0.2, 0.60, 0.5, 1.0),),
        zones=[],
        config=_config(),
        timestamp=1.0,
    )
    snapshot = counter.update(
        camera_id=camera_id,
        tracks=(_track(1, 0.40, 0.2, 0.46, 0.5, 2.0),),
        zones=[],
        config=_config(),
        timestamp=2.0,
    )

    assert snapshot.entries == 0


def test_line_jitter_does_not_create_repeated_crossings() -> None:
    camera_id = uuid.uuid4()
    counter = PeopleCounter()
    for index, left in enumerate([0.48, 0.49, 0.505, 0.495, 0.506], start=1):
        snapshot = counter.update(
            camera_id=camera_id,
            tracks=(_track(1, left, 0.2, left + 0.03, 0.5, float(index)),),
            zones=[],
            config=_config(),
            timestamp=float(index),
        )

    assert snapshot.entries == 0


def test_track_id_replacement_near_recent_crossing_is_suppressed() -> None:
    camera_id = uuid.uuid4()
    counter = PeopleCounter()
    config = _config()
    counter.update(
        camera_id=camera_id,
        tracks=(_track(1, 0.40, 0.2, 0.46, 0.5, 1.0),),
        zones=[],
        config=config,
        timestamp=1.0,
    )
    first = counter.update(
        camera_id=camera_id,
        tracks=(_track(1, 0.54, 0.2, 0.60, 0.5, 2.0),),
        zones=[],
        config=config,
        timestamp=2.0,
    )
    counter.update(
        camera_id=camera_id,
        tracks=(_track(2, 0.43, 0.2, 0.49, 0.5, 3.0),),
        zones=[],
        config=config,
        timestamp=3.0,
    )
    second = counter.update(
        camera_id=camera_id,
        tracks=(_track(2, 0.54, 0.2, 0.60, 0.5, 4.0),),
        zones=[],
        config=config,
        timestamp=4.0,
    )

    assert first.entries == 1
    assert second.entries == 1


def test_temporary_occlusion_preserves_crossing_state() -> None:
    camera_id = uuid.uuid4()
    counter = PeopleCounter()
    start = _track(1, 0.40, 0.2, 0.46, 0.5, 1.0)
    counter.update(camera_id=camera_id, tracks=(start,), zones=[], config=_config(), timestamp=1.0)
    counter.update(
        camera_id=camera_id, tracks=(_lost(start, 1.5),), zones=[], config=_config(), timestamp=1.5
    )
    snapshot = counter.update(
        camera_id=camera_id,
        tracks=(_track(1, 0.54, 0.2, 0.60, 0.5, 2.0),),
        zones=[],
        config=_config(),
        timestamp=2.0,
    )

    assert snapshot.entries == 1


def test_duplicate_tracks_are_suppressed_for_visible_occupancy() -> None:
    tracks = (
        _track(1, 0.1, 0.1, 0.3, 0.5, 1.0),
        _track(2, 0.11, 0.11, 0.31, 0.51, 1.0),
    )

    deduped = suppress_duplicate_tracks(tracks, TrackerQualityConfig(duplicate_iou_threshold=0.7))

    assert len(deduped) == 1


def test_zone_visible_occupancy_counts_only_tracks_inside_zone() -> None:
    camera_id = uuid.uuid4()
    counter = PeopleCounter()
    zone = _zone()
    snapshot = counter.update(
        camera_id=camera_id,
        tracks=(
            _track(1, 0.1, 0.1, 0.2, 0.4, 1.0),
            _track(2, 0.8, 0.1, 0.9, 0.4, 1.0),
        ),
        zones=[zone],
        config=_config(),
        timestamp=1.0,
    )

    assert snapshot.visible_person_count == 2
    assert snapshot.zone_visible_counts[zone.id] == 1


def test_crowd_requires_persistence_and_deduplicates() -> None:
    engine = ZoneRuleEngine()
    camera_id = uuid.uuid4()
    zone = _zone(
        "crowd", crowd_threshold=2, crowd_persistence_seconds=2.0, crowd_cooldown_seconds=30.0
    )
    tracks = (_track(1, 0.1, 0.1, 0.2, 0.4, 1.0), _track(2, 0.2, 0.1, 0.3, 0.4, 1.0))

    assert engine.evaluate_rules(camera_id, tracks, [zone], 1.0) == []
    assert engine.evaluate_rules(camera_id, tracks, [zone], 2.0) == []
    events = engine.evaluate_rules(camera_id, tracks, [zone], 3.1)
    duplicate = engine.evaluate_rules(camera_id, tracks, [zone], 4.0)

    assert len(events) == 1
    assert events[0].event_type == "crowd"
    assert duplicate == []


def test_loitering_uses_explicit_loitering_event_type() -> None:
    engine = ZoneRuleEngine()
    camera_id = uuid.uuid4()
    zone = _zone("generic", loitering_threshold_seconds=2.0)
    track = _track(1, 0.1, 0.1, 0.2, 0.4, 1.0)

    assert engine.evaluate_rules(camera_id, (track,), [zone], 1.0) == []
    events = engine.evaluate_rules(camera_id, (track,), [zone], 3.1)

    assert len(events) == 1
    assert events[0].event_type == "loitering"


def test_intrusion_respects_schedule_and_persistence() -> None:
    engine = ZoneRuleEngine()
    camera_id = uuid.uuid4()
    inactive_zone = _zone("restricted", schedule_config={"active": False})
    active_zone = _zone(
        "restricted", intrusion_min_persistence_seconds=1.0, schedule_config={"active": True}
    )
    track = _track(1, 0.1, 0.1, 0.2, 0.4, 1.0)

    assert engine.evaluate_rules(camera_id, (track,), [inactive_zone], 1.0) == []
    assert engine.evaluate_rules(camera_id, (track,), [active_zone], 1.0) == []
    events = engine.evaluate_rules(camera_id, (track,), [active_zone], 2.1)

    assert len(events) == 1
    assert events[0].event_type == "intrusion"


def test_stream_restart_clears_counting_state() -> None:
    camera_id = uuid.uuid4()
    counter = PeopleCounter()
    counter.update(
        camera_id=camera_id,
        tracks=(_track(1, 0.40, 0.2, 0.46, 0.5, 1.0),),
        zones=[],
        config=_config(),
        timestamp=1.0,
    )
    before = counter.update(
        camera_id=camera_id,
        tracks=(_track(1, 0.54, 0.2, 0.60, 0.5, 2.0),),
        zones=[],
        config=_config(),
        timestamp=2.0,
    )
    counter.reset_camera(camera_id)
    after = counter.update(
        camera_id=camera_id,
        tracks=(_track(1, 0.54, 0.2, 0.60, 0.5, 3.0),),
        zones=[],
        config=_config(),
        timestamp=3.0,
    )

    assert before.entries == 1
    assert after.entries == 0


def test_estimated_occupancy_never_negative() -> None:
    camera_id = uuid.uuid4()
    counter = PeopleCounter()
    exit_config = PeopleIntelligenceConfig(lines=(_line("exit"),), initial_occupancy=0)
    counter.update(
        camera_id=camera_id,
        tracks=(_track(1, 0.40, 0.2, 0.46, 0.5, 1.0),),
        zones=[],
        config=exit_config,
        timestamp=1.0,
    )
    snapshot = counter.update(
        camera_id=camera_id,
        tracks=(_track(1, 0.54, 0.2, 0.60, 0.5, 2.0),),
        zones=[],
        config=exit_config,
        timestamp=2.0,
    )

    assert snapshot.exits == 1
    assert snapshot.estimated_occupancy == 0


def test_cross_camera_state_is_isolated() -> None:
    camera_a = uuid.uuid4()
    camera_b = uuid.uuid4()
    counter = PeopleCounter()
    for camera_id in (camera_a, camera_b):
        counter.update(
            camera_id=camera_id,
            tracks=(_track(1, 0.40, 0.2, 0.46, 0.5, 1.0),),
            zones=[],
            config=_config(),
            timestamp=1.0,
        )
    snapshot_a = counter.update(
        camera_id=camera_a,
        tracks=(_track(1, 0.54, 0.2, 0.60, 0.5, 2.0),),
        zones=[],
        config=_config(),
        timestamp=2.0,
    )
    snapshot_b = counter.update(
        camera_id=camera_b,
        tracks=(_track(1, 0.54, 0.2, 0.60, 0.5, 2.0),),
        zones=[],
        config=_config(),
        timestamp=2.0,
    )

    assert snapshot_a.entries == 1
    assert snapshot_b.entries == 1
