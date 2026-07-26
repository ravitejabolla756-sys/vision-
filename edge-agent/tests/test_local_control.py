from __future__ import annotations

import uuid

import httpx

from visionguard_edge.credentials import InMemoryCameraCredentialStore
from visionguard_edge.local_control import LocalControlServer
from visionguard_edge.rtsp import LocalFrame


class _Manager:
    def __init__(self, camera_id: uuid.UUID) -> None:
        self.camera_id = camera_id

    def local_camera_state(self, camera_id: uuid.UUID) -> tuple[LocalFrame, dict[str, object]]:
        if camera_id != self.camera_id:
            raise KeyError("camera_not_configured")
        return LocalFrame(
            camera_id=camera_id,
            sequence=1,
            captured_monotonic=1.0,
            captured_utc=1.0,
            width=2,
            height=2,
            pixel_format="rgb24",
            buffer=bytes([255, 0, 0] * 4),
        ), {
            "status": "online",
            "people": {"visible": 1, "entries": 0, "exits": 0, "occupancy": 0},
            "vehicles": {"visible": 2, "by_class": {"car": 2}, "by_class_direction": {}},
            "boxes": [],
        }


def test_local_control_requires_exact_origin_and_token_and_never_returns_secrets() -> None:
    camera_id = uuid.uuid4()
    token = "local-control-test-token-0123456789"
    origin = "http://localhost:3000"
    store = InMemoryCameraCredentialStore()
    server = LocalControlServer(
        manager=_Manager(camera_id),  # type: ignore[arg-type]
        credential_store=store,
        host="127.0.0.1",
        port=0,
        token=token,
        allowed_origins={origin},
    )
    server.start()
    host, port = server.address
    base = f"http://{host}:{port}/v1/cameras/{camera_id}"
    headers = {"Origin": origin, "Authorization": f"Bearer {token}"}
    try:
        unauthorized = httpx.get(f"{base}/status", headers={"Origin": origin})
        wrong_origin = httpx.get(
            f"{base}/status",
            headers={"Origin": "https://attacker.example", "Authorization": f"Bearer {token}"},
        )
        embedded = httpx.put(
            f"{base}/credentials",
            headers=headers,
            json={"url": "rtsp://admin:secret@camera.local/stream"},
        )
        configured = httpx.put(
            f"{base}/credentials",
            headers=headers,
            json={
                "url": "rtsp://camera.local/stream",
                "username": "admin",
                "password": "secret",
                "transport": "tcp",
            },
        )
        status = httpx.get(f"{base}/status", headers=headers)
        snapshot = httpx.get(f"{base}/snapshot.jpg", headers=headers)
    finally:
        server.stop()

    assert unauthorized.status_code == 401
    assert wrong_origin.status_code == 403
    assert embedded.status_code == 400
    assert configured.status_code == 200
    assert status.json()["credentials_configured"] is True
    assert "secret" not in status.text
    assert snapshot.headers["content-type"] == "image/jpeg"
