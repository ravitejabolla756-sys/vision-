from __future__ import annotations

import uuid

from visionguard_edge.detection.contracts import (
    BoundingBox,
    Detection,
    TrackedObjectState,
)
from visionguard_edge.detection.counting import (
    MultiCameraObjectCounter,
    MultiClassCountingConfig,
    ObjectCountingLine,
    ObjectCountingZone,
)
from visionguard_edge.detection.multiclass import (
    OBJECT_CLASSES,
    MultiClassDetectionConfig,
    filter_multiclass_detections,
)
from visionguard_edge.detection.trackers import ByteTrackTracker


def _detection(
    object_class: str,
    x1: float,
    *,
    confidence: float = 0.9,
    original: str | None = None,
) -> Detection:
    class_ids = {
        "person": 0,
        "bicycle": 1,
        "car": 2,
        "motorcycle": 3,
        "bus": 5,
        "truck": 7,
        "van": 80,
    }
    return Detection(
        class_id=class_ids[object_class],
        class_name=object_class,
        original_model_class=original or object_class,
        confidence=confidence,
        bounding_box=BoundingBox(x1, 0.3, x1 + 0.12, 0.6),
    )


def _track(
    camera_id: uuid.UUID,
    track_id: int,
    object_class: str,
    x1: float,
    *,
    timestamp: float,
    is_lost: bool = False,
) -> TrackedObjectState:
    return TrackedObjectState(
        track_id=track_id,
        bounding_box=BoundingBox(x1, 0.3, x1 + 0.12, 0.6),
        confidence=0.9,
        class_id=2,
        class_name=object_class,
        is_lost=is_lost,
        first_seen=1.0,
        last_seen=timestamp,
        camera_id=camera_id,
        original_model_class=object_class,
        confirmed=True,
        missing_frame_count=1 if is_lost else 0,
    )


def test_one_car_across_one_hundred_frames_counts_one_unique_visit() -> None:
    camera_id = uuid.uuid4()
    tracker = ByteTrackTracker(
        track_thresh=0.2,
        match_thresh=0.8,
        max_lost_frames=4,
        camera_id=camera_id,
        minimum_confirmed_hits=2,
    )
    counter = MultiCameraObjectCounter()
    config = MultiClassCountingConfig(enabled=True, modes=())

    snapshot = None
    track_ids: set[int] = set()
    for frame in range(100):
        x1 = 0.2 + min(frame, 20) * 0.001
        tracks = tracker.update((_detection("car", x1),), float(frame + 1))
        track_ids.update(track.track_id for track in tracks if not track.is_lost)
        snapshot = counter.update(
            camera_id=camera_id,
            tracks=tracks,
            config=config,
            timestamp=float(frame + 1),
        )

    assert snapshot is not None
    assert track_ids == {1}
    assert snapshot.visible_now["car"] == 1
    assert snapshot.cumulative_unique["car"] == 1


def test_temporary_occlusion_preserves_id_and_does_not_double_count() -> None:
    camera_id = uuid.uuid4()
    tracker = ByteTrackTracker(
        track_thresh=0.2,
        max_lost_frames=4,
        camera_id=camera_id,
        minimum_confirmed_hits=1,
    )
    counter = MultiCameraObjectCounter()
    config = MultiClassCountingConfig(
        enabled=True,
        modes=(),
        lost_track_timeout_seconds=2.0,
    )

    first = tracker.update((_detection("car", 0.2),), 1.0)
    counter.update(camera_id=camera_id, tracks=first, config=config, timestamp=1.0)
    tracker.update((), 1.5)
    lost = tracker.update((), 2.0)
    counter.update(camera_id=camera_id, tracks=lost, config=config, timestamp=2.0)
    returned = tracker.update((_detection("car", 0.205),), 2.5)
    snapshot = counter.update(
        camera_id=camera_id,
        tracks=returned,
        config=config,
        timestamp=2.5,
    )

    assert returned[0].track_id == first[0].track_id
    assert snapshot.cumulative_unique["car"] == 1
    assert snapshot.visible_now["car"] == 1


def test_expired_track_and_valid_reentry_create_a_second_visit() -> None:
    camera_id = uuid.uuid4()
    counter = MultiCameraObjectCounter()
    config = MultiClassCountingConfig(
        enabled=True,
        modes=(),
        lost_track_timeout_seconds=1.0,
    )

    first = counter.update(
        camera_id=camera_id,
        tracks=(_track(camera_id, 1, "car", 0.2, timestamp=1.0),),
        config=config,
        timestamp=1.0,
    )
    empty = counter.update(
        camera_id=camera_id,
        tracks=(),
        config=config,
        timestamp=3.0,
    )
    second = counter.update(
        camera_id=camera_id,
        tracks=(_track(camera_id, 2, "car", 0.2, timestamp=4.0),),
        config=config,
        timestamp=4.0,
    )

    assert first.cumulative_unique["car"] == 1
    assert empty.visible_now["car"] == 0
    assert empty.cumulative_unique["car"] == 1
    assert second.cumulative_unique["car"] == 2


def test_all_classes_remain_separate_and_car_is_not_mapped_to_van() -> None:
    detections = tuple(
        _detection(object_class, 0.02 + index * 0.13)
        for index, object_class in enumerate(OBJECT_CLASSES)
    )
    filtered = filter_multiclass_detections(
        detections,
        MultiClassDetectionConfig(
            confidence_thresholds={item: 0.1 for item in OBJECT_CLASSES},
            minimum_areas={item: 0.0001 for item in OBJECT_CLASSES},
        ),
    )

    assert {item.class_name for item in filtered} == set(OBJECT_CLASSES)
    car = filter_multiclass_detections(
        (_detection("car", 0.2, original="car"),),
        MultiClassDetectionConfig(),
    )
    assert car[0].class_name == "car"
    assert car[0].original_model_class == "car"


def test_tracker_smooths_vehicle_class_and_locks_after_configured_hits() -> None:
    tracker = ByteTrackTracker(
        track_thresh=0.2,
        minimum_confirmed_hits=1,
        class_lock_hits=3,
    )

    first = tracker.update((_detection("car", 0.2),), 1.0)
    second = tracker.update((_detection("truck", 0.205),), 2.0)
    third = tracker.update((_detection("car", 0.21),), 3.0)
    fourth = tracker.update((_detection("bus", 0.215),), 4.0)

    assert {item.track_id for item in (*first, *second, *third, *fourth)} == {1}
    assert third[0].class_name == "car"
    assert fourth[0].class_name == "car"
    assert fourth[0].centroid_history[-1][0] > first[0].centroid_history[0][0]


def test_line_crossing_counts_correct_direction_once() -> None:
    camera_id = uuid.uuid4()
    counter = MultiCameraObjectCounter()
    config = MultiClassCountingConfig(
        enabled=True,
        modes=("line_crossing",),
        lines=(
            ObjectCountingLine(
                id="gate",
                start=(0.5, 0.1),
                end=(0.5, 0.9),
                direction_vector=(1.0, 0.0),
                positive_direction="entry",
                minimum_movement=0.01,
            ),
        ),
    )

    counter.update(
        camera_id=camera_id,
        tracks=(_track(camera_id, 1, "car", 0.35, timestamp=1.0),),
        config=config,
        timestamp=1.0,
    )
    crossed = counter.update(
        camera_id=camera_id,
        tracks=(_track(camera_id, 1, "car", 0.55, timestamp=2.0),),
        config=config,
        timestamp=2.0,
    )
    returned = counter.update(
        camera_id=camera_id,
        tracks=(_track(camera_id, 1, "car", 0.35, timestamp=3.0),),
        config=config,
        timestamp=3.0,
    )

    assert [item.event_kind for item in crossed.actions] == ["line_entry"]
    assert crossed.entered["car"] == 1
    assert returned.exited["car"] == 1
    assert returned.entered["car"] == 1


def test_line_crossing_survives_a_sample_exactly_on_the_line() -> None:
    camera_id = uuid.uuid4()
    counter = MultiCameraObjectCounter()
    config = MultiClassCountingConfig(
        enabled=True,
        modes=("line_crossing",),
        lines=(
            ObjectCountingLine(
                id="gate",
                start=(0.5, 0.1),
                end=(0.5, 0.9),
                direction_vector=(1.0, 0.0),
            ),
        ),
    )

    for timestamp, x1 in ((1.0, 0.35), (2.0, 0.44)):
        counter.update(
            camera_id=camera_id,
            tracks=(_track(camera_id, 1, "car", x1, timestamp=timestamp),),
            config=config,
            timestamp=timestamp,
        )
    crossed = counter.update(
        camera_id=camera_id,
        tracks=(_track(camera_id, 1, "car", 0.55, timestamp=3.0),),
        config=config,
        timestamp=3.0,
    )

    assert [item.event_kind for item in crossed.actions] == ["line_entry"]
    assert crossed.entered["car"] == 1


def test_zone_entry_counts_once_and_visible_count_is_temporary() -> None:
    camera_id = uuid.uuid4()
    counter = MultiCameraObjectCounter()
    config = MultiClassCountingConfig(
        enabled=True,
        modes=("zone_entry",),
        zones=(
            ObjectCountingZone(
                id="yard",
                polygon=[
                    {"x": 0.4, "y": 0.2},
                    {"x": 0.8, "y": 0.2},
                    {"x": 0.8, "y": 0.8},
                    {"x": 0.4, "y": 0.8},
                ],
            ),
        ),
    )

    counter.update(
        camera_id=camera_id,
        tracks=(_track(camera_id, 1, "person", 0.1, timestamp=1.0),),
        config=config,
        timestamp=1.0,
    )
    entered = counter.update(
        camera_id=camera_id,
        tracks=(_track(camera_id, 1, "person", 0.5, timestamp=2.0),),
        config=config,
        timestamp=2.0,
    )
    gone = counter.update(
        camera_id=camera_id,
        tracks=(),
        config=config,
        timestamp=2.5,
    )

    assert [item.event_kind for item in entered.actions] == ["zone_entry"]
    assert entered.entered["person"] == 1
    assert gone.visible_now["person"] == 0
    assert gone.cumulative_unique["person"] == 1


def test_two_cameras_do_not_share_counter_or_tracker_state() -> None:
    first_camera = uuid.uuid4()
    second_camera = uuid.uuid4()
    first_tracker = ByteTrackTracker(track_thresh=0.2, camera_id=first_camera)
    second_tracker = ByteTrackTracker(track_thresh=0.2, camera_id=second_camera)
    counter = MultiCameraObjectCounter()
    config = MultiClassCountingConfig(enabled=True, modes=())

    first_tracks = first_tracker.update((_detection("car", 0.2),), 1.0)
    second_tracks = second_tracker.update((_detection("bus", 0.2),), 1.0)
    first = counter.update(
        camera_id=first_camera,
        tracks=first_tracks,
        config=config,
        timestamp=1.0,
    )
    second = counter.update(
        camera_id=second_camera,
        tracks=second_tracks,
        config=config,
        timestamp=1.0,
    )

    assert first_tracks[0].track_id == second_tracks[0].track_id == 1
    assert first.cumulative_unique["car"] == 1
    assert first.cumulative_unique["bus"] == 0
    assert second.cumulative_unique["bus"] == 1
    assert second.cumulative_unique["car"] == 0


def test_camera_reset_removes_old_track_ids_before_session_recreation() -> None:
    camera_id = uuid.uuid4()
    counter = MultiCameraObjectCounter()
    config = MultiClassCountingConfig(enabled=True, modes=())

    first = counter.update(
        camera_id=camera_id,
        tracks=(_track(camera_id, 1, "car", 0.2, timestamp=1.0),),
        config=config,
        timestamp=1.0,
    )
    counter.reset_camera(camera_id)
    recreated = counter.update(
        camera_id=camera_id,
        tracks=(_track(camera_id, 1, "bus", 0.2, timestamp=2.0),),
        config=config,
        timestamp=2.0,
    )

    assert first.cumulative_unique["car"] == 1
    assert recreated.cumulative_unique["car"] == 0
    assert recreated.cumulative_unique["bus"] == 1
