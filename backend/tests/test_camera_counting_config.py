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
        ]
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
    edge_camera = edge.json()["data"]["cameras"][0]
    assert edge_camera["people_intelligence"]["lines"][0]["direction"] == "entry"
    assert edge_camera["vehicle_intelligence"]["lines"][0]["direction"] == "forward"
    assert "reverse_direction" not in edge_camera["vehicle_intelligence"]["lines"][0]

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

    other = TestClient(client.app)
    register_owner(other, email="owner@counting-other.example.com", slug="counting-other")
    assert other.get(f"/api/v1/cameras/{camera_id}/counting-config").status_code == 404
