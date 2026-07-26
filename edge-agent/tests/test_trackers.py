"""
Unit tests for trackers (ByteTrackTracker, FakeTracker).
"""

from __future__ import annotations

from visionguard_edge.detection.contracts import BoundingBox, Detection
from visionguard_edge.detection.trackers import ByteTrackTracker, FakeTracker


def test_fake_tracker_sequential_ids() -> None:
    tracker = FakeTracker()
    det1 = Detection(
        class_id=0,
        class_name="person",
        confidence=0.8,
        bounding_box=BoundingBox(0.1, 0.1, 0.2, 0.2),
    )
    det2 = Detection(
        class_id=0,
        class_name="person",
        confidence=0.9,
        bounding_box=BoundingBox(0.3, 0.3, 0.4, 0.4),
    )

    res1 = tracker.update((det1,), 1000.0)
    assert len(res1) == 1
    assert res1[0].track_id == 1

    res2 = tracker.update((det2,), 1001.0)
    assert len(res2) == 1
    assert res2[0].track_id == 2

    # Verify reset clears IDs
    tracker.reset()
    res3 = tracker.update((det1,), 1002.0)
    assert res3[0].track_id == 1


def test_bytetrack_tracker_association() -> None:
    tracker = ByteTrackTracker(track_thresh=0.5, match_thresh=0.8)

    # Frame 1: Detection at (0.1, 0.1, 0.2, 0.2)
    det1 = Detection(
        class_id=0,
        class_name="person",
        confidence=0.9,
        bounding_box=BoundingBox(0.1, 0.1, 0.2, 0.2),
    )
    res1 = tracker.update((det1,), 1000.0)
    assert len(res1) == 1
    track_id = res1[0].track_id
    assert track_id > 0
    assert not res1[0].is_lost

    # Frame 2: Slight movement to (0.11, 0.11, 0.21, 0.21) - should keep track ID
    det2 = Detection(
        class_id=0,
        class_name="person",
        confidence=0.95,
        bounding_box=BoundingBox(0.11, 0.11, 0.21, 0.21),
    )
    res2 = tracker.update((det2,), 1001.0)
    assert len(res2) == 1
    assert res2[0].track_id == track_id
    assert not res2[0].is_lost


def test_bytetrack_lost_and_refind() -> None:
    # Set a small max_lost_frames to test pruning
    tracker = ByteTrackTracker(track_thresh=0.5, match_thresh=0.8, max_lost_frames=2)

    det1 = Detection(
        class_id=0,
        class_name="person",
        confidence=0.9,
        bounding_box=BoundingBox(0.1, 0.1, 0.2, 0.2),
    )
    res1 = tracker.update((det1,), 1000.0)
    track_id = res1[0].track_id

    # Frame 2: Empty detections - track marked lost
    res2 = tracker.update((), 1001.0)
    assert len(res2) == 1
    assert res2[0].track_id == track_id
    assert res2[0].is_lost

    # Frame 3: Detection reappears - should refind track
    res3 = tracker.update((det1,), 1002.0)
    assert len(res3) == 1
    assert res3[0].track_id == track_id
    assert not res3[0].is_lost
