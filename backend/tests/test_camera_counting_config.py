from __future__ import annotations

from fastapi.testclient import TestClient

from tests.helpers import csrf_headers, register_owner
from tests.test_cameras import _create_camera
from tests.test_edge_pairing import create_pairing_code, edge_headers, pair_device


def test_counting_lines_are_tenant_scoped_audited_and_sent_to_edge(
    client: TestClient, app_schema: None
) -> None:
    register_owner(client, email="owner@counting-lines.example.com", slug="counting-lines")
    _code_id, raw_code = create_pairing_code(client)
    device_id, credential = pair_device(client, raw_code)
    camera_id = _create_camera(client, device_id)
    payload = {
        "lines": [
            {
                "id": "people-entry",
                "target": "people",
                "direction": "entry",
                "start": {"x": 0.1, "y": 0.5},
                "end": {"x": 0.9, "y": 0.5},
                "reverse_direction": False,
            },
            {
                "id": "vehicle-forward",
                "target": "vehicles",
                "direction": "forward",
                "start": {"x": 0.2, "y": 0.7},
                "end": {"x": 0.8, "y": 0.7},
                "reverse_direction": True,
            },
        ],
        "settings": {
            "counting_enabled": True,
            "counting_modes": ["line_crossing", "zone_entry"],
            "count_classes": [
                "person",
                "car",
                "bus",
                "van",
                "truck",
                "motorcycle",
                "bicycle",
            ],
            "confidence_thresholds": {"person": 0.4, "car": 0.3},
            "minimum_box_areas": {"person": 0.0001, "car": 0.0002},
            "lost_track_timeout_seconds": 2.0,
            "confirmation_hits": 2,
            "class_lock_hits": 3,
            "centroid_history_size": 32,
            "target_inference_fps": 2.0,
            "frame_border_margin": 0.04,
            "frame_inner_margin": 0.08,
            "display": {
                "show_bounding_boxes": True,
                "show_track_trails": False,
                "show_counting_line": True,
                "show_zones": True,
                "show_confidence": True,
                "show_track_ids": True,
            },
        },
    }

    saved = client.put(
        f"/api/v1/cameras/{camera_id}/counting-config",
        headers=csrf_headers(client),
        json=payload,
    )
    loaded = client.get(f"/api/v1/cameras/{camera_id}/counting-config")
    edge = client.get("/api/v1/edge/config", headers=edge_headers(credential))

    assert saved.status_code == 200
    assert loaded.json()["data"]["lines"] == payload["lines"]
    assert loaded.json()["data"]["settings"] == payload["settings"]
    edge_camera = edge.json()["data"]["cameras"][0]
    assert edge_camera["people_intelligence"]["lines"][0]["direction"] == "entry"
    assert edge_camera["vehicle_intelligence"]["lines"][0]["direction"] == "forward"
    assert "reverse_direction" not in edge_camera["vehicle_intelligence"]["lines"][0]
    assert edge_camera["object_counting"] == payload["settings"]

    invalid = client.put(
        f"/api/v1/cameras/{camera_id}/counting-config",
        headers=csrf_headers(client),
        json={
            "lines": [
                {
                    "id": "bad",
                    "target": "people",
                    "direction": "forward",
                    "start": {"x": 0.1, "y": 0.1},
                    "end": {"x": 1.2, "y": 0.9},
                }
            ]
        },
    )
    assert invalid.status_code == 422

    invalid_class = client.put(
        f"/api/v1/cameras/{camera_id}/counting-config",
        headers=csrf_headers(client),
        json={
            "lines": [],
            "settings": {
                "counting_enabled": True,
                "counting_modes": ["line_crossing"],
                "count_classes": ["person", "licence_plate"],
            },
        },
    )
    assert invalid_class.status_code == 422

    other = TestClient(client.app)
    register_owner(other, email="owner@counting-other.example.com", slug="counting-other")
    assert other.get(f"/api/v1/cameras/{camera_id}/counting-config").status_code == 404
