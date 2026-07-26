"""
Unit tests for point-in-polygon checks and ZoneRuleEngine constraint evaluation.
"""

from __future__ import annotations

import uuid

import pytest

from visionguard_edge.config_cache import CachedZone
from visionguard_edge.detection.contracts import BoundingBox, TrackedObjectState
from visionguard_edge.detection.rules import ZoneRuleEngine, get_bottom_center, is_point_in_polygon


def test_get_bottom_center() -> None:
    box = BoundingBox(x1=0.2, y1=0.2, x2=0.4, y2=0.8, is_normalized=True)
    cx, cy = get_bottom_center(box)
    assert pytest.approx(cx) == 0.3
    assert cy == 0.8


def test_is_point_in_polygon() -> None:
    # A simple triangle polygon
    poly = [{"x": 0.0, "y": 0.0}, {"x": 1.0, "y": 0.0}, {"x": 0.5, "y": 1.0}]
    # Inside point
    assert is_point_in_polygon((0.5, 0.5), poly) is True
    # Outside point
    assert is_point_in_polygon((0.1, 0.9), poly) is False


def test_zone_rule_engine_intrusion() -> None:
    engine = ZoneRuleEngine()
    camera_id = uuid.uuid4()
    zone_id = str(uuid.uuid4())

    zone = CachedZone(
        id=zone_id,
        name="restricted_zone",
        zone_type="restricted",
        normalized_polygon=[
            {"x": 0.0, "y": 0.0},
            {"x": 0.5, "y": 0.0},
            {"x": 0.5, "y": 0.5},
            {"x": 0.0, "y": 0.5},
        ],
    )

    # Track outside zone
    t1 = TrackedObjectState(
        track_id=1,
        bounding_box=BoundingBox(0.6, 0.6, 0.7, 0.7),
        confidence=0.9,
        class_id=0,
        class_name="person",
        is_lost=False,
        first_seen=1000.0,
        last_seen=1000.0,
    )
    evts1 = engine.evaluate_rules(camera_id, (t1,), [zone], 1000.0)
    assert len(evts1) == 0

    # Track inside restricted zone (foot point: 0.25, 0.4)
    t2 = TrackedObjectState(
        track_id=1,
        bounding_box=BoundingBox(0.2, 0.2, 0.3, 0.4),
        confidence=0.9,
        class_id=0,
        class_name="person",
        is_lost=False,
        first_seen=1001.0,
        last_seen=1001.0,
    )
    evts2 = engine.evaluate_rules(camera_id, (t2,), [zone], 1001.0)
    assert len(evts2) == 0
    evts3 = engine.evaluate_rules(camera_id, (t2,), [zone], 1002.1)
    assert len(evts3) == 1
    assert evts3[0].event_type == "intrusion"
    assert evts3[0].zone_id == uuid.UUID(zone_id)


def test_zone_rule_engine_crowd() -> None:
    engine = ZoneRuleEngine()
    camera_id = uuid.uuid4()
    zone_id = str(uuid.uuid4())

    # Zone has crowd_threshold=2
    zone = CachedZone(
        id=zone_id,
        name="crowd_zone",
        zone_type="crowd",
        normalized_polygon=[
            {"x": 0.0, "y": 0.0},
            {"x": 0.5, "y": 0.0},
            {"x": 0.5, "y": 0.5},
            {"x": 0.0, "y": 0.5},
        ],
        crowd_threshold=2,
    )

    # Only 1 person inside
    t1 = TrackedObjectState(
        track_id=1,
        bounding_box=BoundingBox(0.2, 0.2, 0.3, 0.4),
        confidence=0.9,
        class_id=0,
        class_name="person",
        is_lost=False,
        first_seen=1000.0,
        last_seen=1000.0,
    )
    evts1 = engine.evaluate_rules(camera_id, (t1,), [zone], 1000.0)
    assert len(evts1) == 0

    # 2 persons inside -> meets crowd threshold
    t2 = TrackedObjectState(
        track_id=2,
        bounding_box=BoundingBox(0.1, 0.1, 0.2, 0.3),
        confidence=0.85,
        class_id=0,
        class_name="person",
        is_lost=False,
        first_seen=1000.0,
        last_seen=1000.0,
    )
    evts2 = engine.evaluate_rules(camera_id, (t1, t2), [zone], 1000.0)
    assert len(evts2) == 0
    evts3 = engine.evaluate_rules(camera_id, (t1, t2), [zone], 1004.0)
    assert len(evts3) == 1
    assert evts3[0].event_type == "crowd"
    assert evts3[0].person_count == 2


def test_zone_rule_engine_loitering() -> None:
    engine = ZoneRuleEngine()
    camera_id = uuid.uuid4()
    zone_id = str(uuid.uuid4())

    zone = CachedZone(
        id=zone_id,
        name="generic_zone",
        zone_type="generic",
        normalized_polygon=[
            {"x": 0.0, "y": 0.0},
            {"x": 0.5, "y": 0.0},
            {"x": 0.5, "y": 0.5},
            {"x": 0.0, "y": 0.5},
        ],
        loitering_threshold_seconds=5.0,
    )

    t1 = TrackedObjectState(
        track_id=1,
        bounding_box=BoundingBox(0.2, 0.2, 0.3, 0.4),
        confidence=0.9,
        class_id=0,
        class_name="person",
        is_lost=False,
        first_seen=1000.0,
        last_seen=1000.0,
    )

    # Dwell time: 0 seconds (threshold: 5 seconds)
    evts1 = engine.evaluate_rules(camera_id, (t1,), [zone], 1000.0, loitering_threshold_seconds=5.0)
    assert len(evts1) == 0

    # Dwell time: 6 seconds -> loitering triggers
    evts2 = engine.evaluate_rules(camera_id, (t1,), [zone], 1006.0, loitering_threshold_seconds=5.0)
    assert len(evts2) == 1
    assert evts2[0].event_type == "loitering"
