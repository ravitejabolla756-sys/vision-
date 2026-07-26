"""
Image pre-processing and post-processing utilities.
"""

from __future__ import annotations

import numpy as np
from PIL import Image


def resize_letterbox(
    image_bytes: bytes,
    src_w: int,
    src_h: int,
    target_w: int,
    target_h: int,
    pixel_format: str = "rgb24",
) -> tuple[np.ndarray, float, int, int]:
    """
    Resizes image with aspect ratio preservation (letterboxing).
    Returns (preprocessed_image_ndarray, scale_ratio, pad_left, pad_top).
    The returned numpy array has shape (target_h, target_w, 3) and uint8 type.
    """
    if pixel_format != "rgb24":
        raise ValueError(f"Unsupported pixel format: {pixel_format}")

    # Reconstruct Pillow Image
    img = Image.frombytes("RGB", (src_w, src_h), image_bytes)

    # Compute scale and padding
    scale = min(target_w / src_w, target_h / src_h)
    new_w = int(src_w * scale)
    new_h = int(src_h * scale)

    # Resize image
    img_resized = img.resize((new_w, new_h), Image.Resampling.BILINEAR)

    # Create target canvas (gray padding by default)
    canvas = Image.new("RGB", (target_w, target_h), (114, 114, 114))
    pad_left = (target_w - new_w) // 2
    pad_top = (target_h - new_h) // 2
    canvas.paste(img_resized, (pad_left, pad_top))

    return np.array(canvas, dtype=np.uint8), scale, pad_left, pad_top


def normalize_to_tensor(
    image_np: np.ndarray,
    norm_mean: tuple[float, float, float] = (0.0, 0.0, 0.0),
    norm_std: tuple[float, float, float] = (1.0, 1.0, 1.0),
) -> np.ndarray:
    """
    Normalizes image pixel values to [0.0, 1.0], subtracts mean, divides by std.
    Converts from HWC (Height, Width, Channel) to CHW (Channel, Height, Width) format.
    Adds batch dimension: returns shape (1, 3, target_h, target_w) and float32 type.
    """
    # [0, 255] to [0.0, 1.0]
    data = image_np.astype(np.float32) / 255.0

    # Normalize channels
    for c in range(3):
        data[..., c] = (data[..., c] - norm_mean[c]) / norm_std[c]

    # HWC to CHW
    data = data.transpose(2, 0, 1)

    # Add batch dimension (1, C, H, W)
    return np.expand_dims(data, axis=0)


def compute_iou(
    box1: tuple[float, float, float, float],
    box2: tuple[float, float, float, float],
) -> float:
    """
    Calculates Intersection-over-Union (IoU) of two boxes: (x1, y1, x2, y2).
    """
    x1 = max(box1[0], box2[0])
    y1 = max(box1[1], box2[1])
    x2 = min(box1[2], box2[2])
    y2 = min(box1[3], box2[3])

    intersection = max(0.0, x2 - x1) * max(0.0, y2 - y1)
    area1 = (box1[2] - box1[0]) * (box1[3] - box1[1])
    area2 = (box2[2] - box2[0]) * (box2[3] - box2[1])
    union = area1 + area2 - intersection

    if union <= 0.0:
        return 0.0
    return intersection / union


def non_maximum_suppression(
    boxes: np.ndarray, scores: np.ndarray, class_ids: np.ndarray, iou_threshold: float
) -> list[int]:
    """
    Performs Class-aware Non-Maximum Suppression (NMS).
    boxes: ndarray of shape (N, 4) with elements (x1, y1, x2, y2).
    scores: ndarray of shape (N,).
    class_ids: ndarray of shape (N,).
    Returns list of indices to keep.
    """
    if len(boxes) == 0:
        return []

    keep = []
    # Find unique classes
    unique_classes = np.unique(class_ids)

    for c in unique_classes:
        class_indices = np.where(class_ids == c)[0]
        class_boxes = boxes[class_indices]
        class_scores = scores[class_indices]

        # Sort class scores in descending order
        order = class_scores.argsort()[::-1]

        while order.size > 0:
            idx = order[0]
            keep.append(int(class_indices[idx]))

            if order.size == 1:
                break

            # Compute IoU between the chosen box and remaining boxes
            chosen_box = class_boxes[idx]
            other_boxes = class_boxes[order[1:]]

            ious = np.array([compute_iou(chosen_box, other_box) for other_box in other_boxes])

            # Keep boxes with IoU less than the threshold
            inds = np.where(ious <= iou_threshold)[0]
            order = order[inds + 1]

    return keep


def map_boxes_to_source(
    boxes: np.ndarray, scale: float, pad_left: int, pad_top: int, src_w: int, src_h: int
) -> np.ndarray:
    """
    Maps bounding boxes back to source frame coordinates from letterbox padded dimensions.
    boxes: ndarray of shape (N, 4) containing (x1, y1, x2, y2).
    Returns coordinates scaled and clamped to [0, src_w] and [0, src_h] respectively.
    """
    if len(boxes) == 0:
        return boxes

    mapped = boxes.copy()
    # Subtract padding
    mapped[:, [0, 2]] = (mapped[:, [0, 2]] - pad_left) / scale
    mapped[:, [1, 3]] = (mapped[:, [1, 3]] - pad_top) / scale

    # Clamp coordinates to original image bounds
    mapped[:, [0, 2]] = np.clip(mapped[:, [0, 2]], 0, src_w)
    mapped[:, [1, 3]] = np.clip(mapped[:, [1, 3]], 0, src_h)

    return mapped
