from __future__ import annotations

import uuid
from typing import Any

from visionguard_edge.config_cache import CachedZone
from visionguard_edge.detection.contracts import BoundingBox, Detection, TrackedObjectState
from visionguard_edge.detection.vehicle import (
    VehicleCounter,
    VehicleDetectionFilterConfig,
    VehicleEventConfig,
    VehicleIntelligenceConfig,
    VehicleLineConfig,
    VehicleTrackerQualityConfig,
    filter_vehicle_detections,
    suppress_duplicate_vehicle_tracks,
)
from visionguard_edge.detectors.onnx_person import coco_class_name


def _track(
    track_id: int,
    vehicle_class: str,
    x1: float,
    y1: float,
    x2: float,
    y2: float,
    ts: float,
) -> TrackedObjectState:
    return TrackedObjectState(
        track_id=track_id,
        bounding_box=BoundingBox(x1, y1, x2, y2),
        confidence=0.9,
        class_id={"bicycle": 1, "car": 2, "motorcycle": 3, "bus": 5, "truck": 7}[vehicle_class],
        class_name=vehicle_class,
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


def _line(direction: str = "entry") -> VehicleLineConfig:
    return VehicleLineConfig(
        id="road-line",
        direction=direction,  # type: ignore[arg-type]
        start=(0.5, 0.0),
        end=(0.5, 1.0),
        direction_vector=(1.0, 0.0),
        minimum_track_age_seconds=0.1,
        minimum_movement_distance=0.03,
        cooldown_seconds=10.0,
    )


def _config(**event_overrides: Any) -> VehicleIntelligenceConfig:
    return VehicleIntelligenceConfig(
        lines=(_line(),),
        events=VehicleEventConfig(**event_overrides),
    )


def _zone(zone_type: str, **extra: Any) -> CachedZone:
    return CachedZone(
        id=str(uuid.uuid4()),
        name="Traffic zone",
        zone_type=zone_type,
        normalized_polygon=[
            {"x": 0.0, "y": 0.0},
            {"x": 0.7, "y": 0.0},
            {"x": 0.7, "y": 0.7},
            {"x": 0.0, "y": 0.7},
        ],
        **extra,
    )


def test_coco_vehicle_class_mapping() -> None:
    assert coco_class_name(1) == "bicycle"
    assert coco_class_name(2) == "car"
    assert coco_class_name(3) == "motorcycle"
    assert coco_class_name(5) == "bus"
    assert coco_class_name(7) == "truck"


def test_filter_vehicle_detections_uses_allowed_classes_and_coco_ids() -> None:
    detections = (
        Detection(2, "car", 0.8, BoundingBox(0.1, 0.1, 0.3, 0.3)),
        Detection(0, "person", 0.9, BoundingBox(0.1, 0.1, 0.3, 0.6)),
        Detection(7, "class_7", 0.8, BoundingBox(0.4, 0.1, 0.6, 0.3)),
    )

    kept = filter_vehicle_detections(
        detections,
        VehicleDetectionFilterConfig(allowed_classes=("car", "truck")),
    )

    assert [item.class_name for item in kept] == ["car", "truck"]


def test_directional_crossing_counts_by_vehicle_class() -> None:
    camera_id = uuid.uuid4()
    counter = VehicleCounter()
    config = _config()
    counter.update(
        camera_id=camera_id,
        tracks=(_track(1, "car", 0.35, 0.2, 0.45, 0.4, 1.0),),
        zones=[],
        config=config,
        timestamp=1.0,
    )
    snapshot = counter.update(
        camera_id=camera_id,
        tracks=(_track(1, "car", 0.55, 0.2, 0.65, 0.4, 2.0),),
        zones=[],
        config=config,
        timestamp=2.0,
    )

    assert snapshot.line_counts_by_class_direction["car"]["entry"] == 1
    assert snapshot.visible_by_class["car"] == 1
    assert snapshot.currently_visible == 1
    assert snapshot.events[0].event_type == "vehicle_count"


def test_wrong_way_candidate_is_event_not_count() -> None:
    camera_id = uuid.uuid4()
    counter = VehicleCounter()
    config = _config()
    counter.update(
        camera_id=camera_id,
        tracks=(_track(1, "truck", 0.55, 0.2, 0.65, 0.4, 1.0),),
        zones=[],
        config=config,
        timestamp=1.0,
    )
    snapshot = counter.update(
        camera_id=camera_id,
        tracks=(_track(1, "truck", 0.35, 0.2, 0.45, 0.4, 2.0),),
        zones=[],
        config=config,
        timestamp=2.0,
    )

    assert snapshot.line_counts_by_class_direction == {}
    assert snapshot.events[0].event_type == "wrong_direction_candidate"


def test_duplicate_tracks_are_suppressed() -> None:
    tracks = (
        _track(1, "bus", 0.1, 0.1, 0.4, 0.4, 1.0),
        _track(2, "bus", 0.11, 0.11, 0.41, 0.41, 1.0),
    )

    deduped = suppress_duplicate_vehicle_tracks(
        tracks,
        VehicleTrackerQualityConfig(duplicate_iou_threshold=0.7),
    )

    assert len(deduped) == 1


def test_track_loss_removes_visible_vehicle() -> None:
    camera_id = uuid.uuid4()
    counter = VehicleCounter()
    track = _track(1, "motorcycle", 0.1, 0.1, 0.2, 0.2, 1.0)
    visible = counter.update(
        camera_id=camera_id,
        tracks=(track,),
        zones=[],
        config=_config(),
        timestamp=1.0,
    )
    lost = counter.update(
        camera_id=camera_id,
        tracks=(_lost(track, 2.0),),
        zones=[],
        config=_config(),
        timestamp=2.0,
    )

    assert visible.currently_visible == 1
    assert lost.currently_visible == 0


def test_multiple_lanes_have_independent_zone_counts() -> None:
    camera_id = uuid.uuid4()
    counter = VehicleCounter()
    lane_a = _zone("road_lane")
    lane_b = CachedZone(
        id=str(uuid.uuid4()),
        name="Lane B",
        zone_type="road_lane",
        normalized_polygon=[
            {"x": 0.7, "y": 0.0},
            {"x": 1.0, "y": 0.0},
            {"x": 1.0, "y": 0.7},
            {"x": 0.7, "y": 0.7},
        ],
    )
    snapshot = counter.update(
        camera_id=camera_id,
        tracks=(
            _track(1, "car", 0.1, 0.1, 0.2, 0.2, 1.0),
            _track(2, "bus", 0.8, 0.1, 0.9, 0.2, 1.0),
        ),
        zones=[lane_a, lane_b],
        config=_config(),
        timestamp=1.0,
    )

    assert snapshot.zone_visible_counts[lane_a.id]["car"] == 1
    assert snapshot.zone_visible_counts[lane_b.id]["bus"] == 1


def test_stopped_vehicle_candidate_requires_duration_in_no_stop_zone() -> None:
    camera_id = uuid.uuid4()
    counter = VehicleCounter()
    zone = _zone("no_stop")
    config = VehicleIntelligenceConfig(
        events=VehicleEventConfig(stopped_duration_seconds=2.0, stopped_speed_threshold=0.01)
    )
    track = _track(1, "car", 0.1, 0.1, 0.2, 0.2, 1.0)

    assert (
        counter.update(
            camera_id=camera_id, tracks=(track,), zones=[zone], config=config, timestamp=1.0
        ).events
        == ()
    )
    events = counter.update(
        camera_id=camera_id, tracks=(track,), zones=[zone], config=config, timestamp=3.1
    ).events

    assert len(events) == 1
    assert events[0].event_type == "stopped_vehicle_candidate"
    assert (
        counter.update(
            camera_id=camera_id, tracks=(track,), zones=[zone], config=config, timestamp=4.0
        ).events
        == ()
    )


def test_congestion_candidate_requires_persistence() -> None:
    camera_id = uuid.uuid4()
    counter = VehicleCounter()
    zone = _zone("road_lane")
    config = VehicleIntelligenceConfig(
        events=VehicleEventConfig(congestion_threshold=2, congestion_persistence_seconds=2.0)
    )
    tracks = (
        _track(1, "car", 0.1, 0.1, 0.2, 0.2, 1.0),
        _track(2, "truck", 0.3, 0.1, 0.4, 0.2, 1.0),
    )

    assert (
        counter.update(
            camera_id=camera_id, tracks=tracks, zones=[zone], config=config, timestamp=1.0
        ).events
        == ()
    )
    assert (
        counter.update(
            camera_id=camera_id, tracks=tracks, zones=[zone], config=config, timestamp=2.0
        ).events
        == ()
    )
    events = counter.update(
        camera_id=camera_id, tracks=tracks, zones=[zone], config=config, timestamp=3.1
    ).events

    assert events[0].event_type == "congestion_candidate"
    assert (
        counter.update(
            camera_id=camera_id, tracks=tracks, zones=[zone], config=config, timestamp=4.0
        ).events
        == ()
    )


def test_stream_restart_clears_vehicle_counts() -> None:
    camera_id = uuid.uuid4()
    counter = VehicleCounter()
    config = _config()
    counter.update(
        camera_id=camera_id,
        tracks=(_track(1, "car", 0.35, 0.2, 0.45, 0.4, 1.0),),
        zones=[],
        config=config,
        timestamp=1.0,
    )
    before = counter.update(
        camera_id=camera_id,
        tracks=(_track(1, "car", 0.55, 0.2, 0.65, 0.4, 2.0),),
        zones=[],
        config=config,
        timestamp=2.0,
    )
    counter.reset_camera(camera_id)
    after = counter.update(
        camera_id=camera_id,
        tracks=(_track(1, "car", 0.55, 0.2, 0.65, 0.4, 3.0),),
        zones=[],
        config=config,
        timestamp=3.0,
    )

    assert before.line_counts_by_class_direction["car"]["entry"] == 1
    assert after.line_counts_by_class_direction == {}


def test_cross_camera_state_is_isolated() -> None:
    camera_a = uuid.uuid4()
    camera_b = uuid.uuid4()
    counter = VehicleCounter()
    config = _config()
    for camera_id in (camera_a, camera_b):
        counter.update(
            camera_id=camera_id,
            tracks=(_track(1, "car", 0.35, 0.2, 0.45, 0.4, 1.0),),
            zones=[],
            config=config,
            timestamp=1.0,
        )
    snapshot_a = counter.update(
        camera_id=camera_a,
        tracks=(_track(1, "car", 0.55, 0.2, 0.65, 0.4, 2.0),),
        zones=[],
        config=config,
        timestamp=2.0,
    )
    snapshot_b = counter.update(
        camera_id=camera_b,
        tracks=(_track(1, "car", 0.55, 0.2, 0.65, 0.4, 2.0),),
        zones=[],
        config=config,
        timestamp=2.0,
    )

    assert snapshot_a.line_counts_by_class_direction["car"]["entry"] == 1
    assert snapshot_b.line_counts_by_class_direction["car"]["entry"] == 1
