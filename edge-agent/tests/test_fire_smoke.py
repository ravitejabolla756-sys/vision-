"""
Unit tests for local Fire and Smoke detection rules (FireSmokeDetectorVerifier).
"""

from __future__ import annotations

import uuid

import pytest

from visionguard_edge.detection.contracts import BoundingBox, Detection
from visionguard_edge.detection.fire_smoke import FireSmokeDetectorVerifier


def test_fire_persistence_rule() -> None:
    # Requires 3 consecutive frames with overlapping detections
    verifier = FireSmokeDetectorVerifier(fire_persistence=3, smoke_persistence=5)
    camera_id = uuid.uuid4()

    det_f1 = Detection(0, "fire", 0.8, BoundingBox(0.1, 0.1, 0.3, 0.3))
    det_f2 = Detection(0, "fire", 0.85, BoundingBox(0.12, 0.12, 0.32, 0.32))

    # Frame 1: Fire detected
    res1 = verifier.process_frame(camera_id, (det_f1,), 1000.0)
    assert len(res1) == 0

    # Frame 2: Fire detected (spatial overlap exists)
    res2 = verifier.process_frame(camera_id, (det_f2,), 1001.0)
    assert len(res2) == 0

    # Frame 3: Fire detected (spatial overlap exists) -> Verified
    res3 = verifier.process_frame(camera_id, (det_f2,), 1002.0)
    assert len(res3) == 1
    assert res3[0].event_type == "fire"
    # average conf: (0.8 + 0.85 + 0.85)/3 = 0.8333
    assert res3[0].confidence == pytest.approx(0.8333, abs=1e-3)


def test_fire_persistence_single_frame_false_signal() -> None:
    verifier = FireSmokeDetectorVerifier(fire_persistence=3, smoke_persistence=5)
    camera_id = uuid.uuid4()

    det_f1 = Detection(0, "fire", 0.8, BoundingBox(0.1, 0.1, 0.3, 0.3))

    # Frame 1: Fire detected
    assert len(verifier.process_frame(camera_id, (det_f1,), 1000.0)) == 0

    # Frame 2: No fire detected -> breaks persistence sequence
    assert len(verifier.process_frame(camera_id, (), 1001.0)) == 0

    # Frame 3: Fire detected again -> resets sequence (counts as 1st frame)
    assert len(verifier.process_frame(camera_id, (det_f1,), 1002.0)) == 0


def test_fire_cooldown() -> None:
    verifier = FireSmokeDetectorVerifier(fire_persistence=3, fire_cooldown=10.0)
    camera_id = uuid.uuid4()

    det_f1 = Detection(0, "fire", 0.8, BoundingBox(0.1, 0.1, 0.3, 0.3))

    # Trigger initial event
    verifier.process_frame(camera_id, (det_f1,), 1000.0)
    verifier.process_frame(camera_id, (det_f1,), 1001.0)
    res = verifier.process_frame(camera_id, (det_f1,), 1002.0)
    assert len(res) == 1

    # Keep feeding fire detections - should not trigger due to 10s cooldown
    verifier.process_frame(camera_id, (det_f1,), 1003.0)
    res_cooldown = verifier.process_frame(camera_id, (det_f1,), 1004.0)
    assert len(res_cooldown) == 0

    # Exceed cooldown time limit (1002.0 + 10.0 = 1012.0)
    verifier.process_frame(camera_id, (det_f1,), 1010.0)
    verifier.process_frame(camera_id, (det_f1,), 1011.0)
    res_after = verifier.process_frame(camera_id, (det_f1,), 1012.0)
    assert len(res_after) == 1
