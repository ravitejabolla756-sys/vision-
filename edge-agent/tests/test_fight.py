"""
Unit tests for FightDetectorFusion.
"""

from __future__ import annotations

import uuid

from visionguard_edge.detection.contracts import BoundingBox, TrackedObjectState
from visionguard_edge.detection.fight import FightDetectorFusion


def test_fight_fusion_proximity_trigger() -> None:
    fusion = FightDetectorFusion(
        proximity_threshold=0.2, velocity_threshold=0.5, buffer_duration=2.0, cooldown=10.0
    )
    camera_id = uuid.uuid4()

    # Two persons standing far apart
    t1 = TrackedObjectState(
        1, BoundingBox(0.1, 0.1, 0.2, 0.2), 0.9, 0, "person", False, 1000.0, 1000.0
    )
    t2 = TrackedObjectState(
        2, BoundingBox(0.8, 0.8, 0.9, 0.9), 0.9, 0, "person", False, 1000.0, 1000.0
    )

    # Frame 1: Far apart -> No event
    assert len(fusion.update(camera_id, (t1, t2), 1000.0)) == 0

    # Frame 2: Stand close (center difference < 0.2)
    # Centers: t1 (0.15, 0.15), t3 (0.25, 0.25) -> dist = sqrt(0.02) = 0.1414 < 0.2
    t3 = TrackedObjectState(
        2, BoundingBox(0.2, 0.2, 0.3, 0.3), 0.9, 0, "person", False, 1000.0, 1001.0
    )

    # Frame 2 at 1001.0: First seen close. Relative velocity is 0.1/1.0 = 0.1 < 0.5.
    # No event yet (needs velocity or buffer_duration).
    assert len(fusion.update(camera_id, (t1, t3), 1001.0)) == 0

    # Frame 3 at 1003.1: Exceeds 2.0s buffer duration -> Trigger event
    res = fusion.update(camera_id, (t1, t3), 1003.1)
    assert len(res) == 1
    assert res[0].event_type == "fight"
    assert res[0].person_count == 2


def test_fight_fusion_velocity_trigger() -> None:
    fusion = FightDetectorFusion(
        proximity_threshold=0.2, velocity_threshold=0.3, buffer_duration=5.0, cooldown=10.0
    )
    camera_id = uuid.uuid4()

    # Frame 1: Person 1 at (0.1, 0.1), Person 2 at (0.2, 0.2) -> Close
    t1_f1 = TrackedObjectState(
        1, BoundingBox(0.1, 0.1, 0.2, 0.2), 0.9, 0, "person", False, 1000.0, 1000.0
    )
    t2_f1 = TrackedObjectState(
        2, BoundingBox(0.18, 0.18, 0.28, 0.28), 0.9, 0, "person", False, 1000.0, 1000.0
    )
    assert len(fusion.update(camera_id, (t1_f1, t2_f1), 1000.0)) == 0

    # Frame 2: Person 2 moves rapidly away but still close
    # Person 1 stays. Person 2 moves to (0.22, 0.22) in 0.1s -> dy/dt = 0.4 relative velocity > 0.3
    t2_f2 = TrackedObjectState(
        2, BoundingBox(0.22, 0.22, 0.32, 0.32), 0.9, 0, "person", False, 1000.0, 1000.1
    )
    res = fusion.update(camera_id, (t1_f1, t2_f2), 1000.1)
    assert len(res) == 1
    assert res[0].event_type == "fight"
