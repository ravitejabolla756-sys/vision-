"""
Tests for image pre-processing and post-processing.
"""

from __future__ import annotations

import numpy as np
import pytest

from visionguard_edge.detection.processing import (
    compute_iou,
    map_boxes_to_source,
    non_maximum_suppression,
    normalize_to_tensor,
    resize_letterbox,
)


def test_resize_letterbox() -> None:
    # 640x480 source image (raw bytes representing RGB)
    src_w, src_h = 640, 480
    image_bytes = b"\x00" * (src_w * src_h * 3)

    target_w, target_h = 640, 640
    processed, scale, pad_left, pad_top = resize_letterbox(
        image_bytes, src_w, src_h, target_w, target_h
    )

    assert processed.shape == (640, 640, 3)
    assert scale == 1.0  # since min(640/640, 640/480) = min(1.0, 1.33) = 1.0
    assert pad_left == 0
    assert pad_top == 80  # (640 - 480) // 2 = 80

    # Test unsupported pixel format
    with pytest.raises(ValueError, match="Unsupported pixel format"):
        resize_letterbox(image_bytes, src_w, src_h, target_w, target_h, pixel_format="yuv420p")


def test_normalize_to_tensor() -> None:
    img = np.ones((640, 640, 3), dtype=np.uint8) * 255
    mean = (0.5, 0.5, 0.5)
    std = (0.5, 0.5, 0.5)

    tensor = normalize_to_tensor(img, norm_mean=mean, norm_std=std)

    # Output shape should be (1, 3, 640, 640)
    assert tensor.shape == (1, 3, 640, 640)
    # 255 normalized to [0,1] is 1.0. (1.0 - 0.5) / 0.5 = 1.0
    assert np.allclose(tensor, 1.0)


def test_compute_iou() -> None:
    box1 = (0.0, 0.0, 10.0, 10.0)
    box2 = (5.0, 5.0, 15.0, 15.0)

    iou = compute_iou(box1, box2)
    # intersection = 5 * 5 = 25
    # union = 100 + 100 - 25 = 175
    # iou = 25 / 175 = 0.142857
    assert pytest.approx(iou) == 25.0 / 175.0

    # No overlap
    box3 = (20.0, 20.0, 30.0, 30.0)
    assert compute_iou(box1, box3) == 0.0


def test_non_maximum_suppression() -> None:
    boxes = np.array(
        [
            [10.0, 10.0, 50.0, 50.0],
            [12.0, 12.0, 48.0, 48.0],  # Overlapping box 1 (IoU high)
            [100.0, 100.0, 150.0, 150.0],  # Non-overlapping box
        ],
        dtype=np.float32,
    )

    scores = np.array([0.9, 0.8, 0.85], dtype=np.float32)
    class_ids = np.array([0, 0, 0], dtype=np.int32)

    keep = non_maximum_suppression(boxes, scores, class_ids, iou_threshold=0.5)

    # Should keep box 0 and box 2, suppress box 1
    assert keep == [0, 2]


def test_map_boxes_to_source() -> None:
    # Target size was 640x640, letterboxed from 640x480 source
    # Scale = 1.0, pad_left = 0, pad_top = 80
    boxes = np.array([[100.0, 180.0, 200.0, 380.0]], dtype=np.float32)

    mapped = map_boxes_to_source(boxes, scale=1.0, pad_left=0, pad_top=80, src_w=640, src_h=480)

    # x coordinates remain same
    assert mapped[0][0] == 100.0
    assert mapped[0][2] == 200.0
    # y coordinates: y - pad_top -> 180 - 80 = 100, 380 - 80 = 300
    assert mapped[0][1] == 100.0
    assert mapped[0][3] == 300.0
