from __future__ import annotations


def validate_normalized_polygon(polygon: object) -> list[dict[str, float]]:
    if not isinstance(polygon, list) or len(polygon) < 3:
        raise ValueError("normalized_polygon must contain at least three points")

    normalized: list[dict[str, float]] = []
    for point in polygon:
        if not isinstance(point, dict) or "x" not in point or "y" not in point:
            raise ValueError("each polygon point must contain x and y")

        x = float(point["x"])
        y = float(point["y"])
        if not 0 <= x <= 1 or not 0 <= y <= 1:
            raise ValueError("polygon coordinates must remain between 0 and 1")

        normalized.append({"x": x, "y": y})

    return normalized
