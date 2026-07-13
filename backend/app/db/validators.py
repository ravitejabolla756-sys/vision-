from __future__ import annotations

import math

MAX_POLYGON_POINTS = 20


def validate_normalized_polygon(polygon: object) -> list[dict[str, float]]:
    if not isinstance(polygon, list) or len(polygon) < 3:
        raise ValueError("normalized_polygon must contain at least three points")
    if len(polygon) > MAX_POLYGON_POINTS:
        raise ValueError("normalized_polygon contains too many points")

    normalized: list[dict[str, float]] = []
    for point in polygon:
        if not isinstance(point, dict) or set(point) != {"x", "y"}:
            raise ValueError("each polygon point must contain only x and y")

        x = _finite_coordinate(point["x"])
        y = _finite_coordinate(point["y"])
        if not 0 <= x <= 1 or not 0 <= y <= 1:
            raise ValueError("polygon coordinates must remain between 0 and 1")

        candidate = {"x": x, "y": y}
        if normalized and normalized[-1] == candidate:
            raise ValueError("polygon must not contain duplicate adjacent points")
        normalized.append(candidate)

    if normalized[0] == normalized[-1]:
        raise ValueError("polygon must not repeat the first point at the end")
    if _polygon_area(normalized) == 0:
        raise ValueError("polygon area must be non-zero")
    if _has_self_intersection(normalized):
        raise ValueError("polygon must not self-intersect")

    return normalized


def _finite_coordinate(value: object) -> float:
    if isinstance(value, bool):
        raise ValueError("polygon coordinates must be numbers")
    if not isinstance(value, int | float | str):
        raise ValueError("polygon coordinates must be numbers")
    try:
        coordinate = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError("polygon coordinates must be numbers") from exc
    if not math.isfinite(coordinate):
        raise ValueError("polygon coordinates must be finite")
    return coordinate


def _polygon_area(points: list[dict[str, float]]) -> float:
    area = 0.0
    for index, point in enumerate(points):
        next_point = points[(index + 1) % len(points)]
        area += point["x"] * next_point["y"] - next_point["x"] * point["y"]
    return abs(area) / 2


def _has_self_intersection(points: list[dict[str, float]]) -> bool:
    edges = [(points[index], points[(index + 1) % len(points)]) for index in range(len(points))]
    for first_index, first in enumerate(edges):
        for second_index, second in enumerate(edges):
            if second_index <= first_index:
                continue
            if abs(first_index - second_index) == 1:
                continue
            if first_index == 0 and second_index == len(edges) - 1:
                continue
            if _segments_intersect(first[0], first[1], second[0], second[1]):
                return True
    return False


def _segments_intersect(
    a: dict[str, float],
    b: dict[str, float],
    c: dict[str, float],
    d: dict[str, float],
) -> bool:
    def orientation(p: dict[str, float], q: dict[str, float], r: dict[str, float]) -> float:
        return (q["y"] - p["y"]) * (r["x"] - q["x"]) - (q["x"] - p["x"]) * (r["y"] - q["y"])

    first = orientation(a, b, c)
    second = orientation(a, b, d)
    third = orientation(c, d, a)
    fourth = orientation(c, d, b)
    return (first > 0) != (second > 0) and (third > 0) != (fourth > 0)
