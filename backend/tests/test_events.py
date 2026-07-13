from __future__ import annotations

import uuid
from typing import Any, cast

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.dependencies.events import get_object_storage
from app.db.enums import UserRole
from app.db.models import AuditLog
from app.db.session import get_session_factory
from app.services.storage import ObjectMetadata
from tests.helpers import add_staff_user, csrf_headers, login, register_owner
from tests.test_cameras import _create_camera
from tests.test_edge_pairing import create_pairing_code, edge_headers, pair_device


class FakeObjectStorage:
    def __init__(self) -> None:
        self.metadata: dict[str, ObjectMetadata] = {}
        self.deleted: list[str] = []

    def presigned_put(
        self,
        *,
        key: str,
        content_type: str,
        expires_in_seconds: int,
    ) -> str:
        self.metadata[key] = ObjectMetadata(
            size_bytes=1234,
            content_type=content_type,
            checksum="etag-123",
        )
        return f"https://storage.local/upload/{key}?expires={expires_in_seconds}"

    def presigned_get(self, *, key: str, expires_in_seconds: int) -> str:
        return f"https://storage.local/read/{key}?expires={expires_in_seconds}"

    def head_object(self, *, key: str) -> ObjectMetadata:
        return self.metadata[key]

    def delete_object(self, *, key: str) -> None:
        self.deleted.append(key)


def _pair_camera(client: TestClient) -> tuple[uuid.UUID, str, uuid.UUID]:
    _code_id, raw_code = create_pairing_code(client)
    device_id, credential = pair_device(client, raw_code)
    camera_id = _create_camera(client, device_id)
    return device_id, credential, camera_id


def _event_payload(camera_id: uuid.UUID, edge_event_id: str = "evt-1") -> dict[str, object]:
    return {
        "edge_event_id": edge_event_id,
        "camera_id": str(camera_id),
        "event_type": "intrusion",
        "confidence": 0.91,
        "occurred_at": "2026-07-13T10:00:00Z",
        "edge_detected_at": "2026-07-13T10:00:01Z",
        "person_count": 1,
        "metadata": {
            "simulated": True,
            "source": "edge_simulator",
            "detection_boxes": [
                {"x": 0.2, "y": 0.2, "width": 0.2, "height": 0.4, "confidence": 0.91}
            ],
        },
    }


def _ingest_event(client: TestClient, credential: str, camera_id: uuid.UUID) -> uuid.UUID:
    response = client.post(
        "/api/v1/edge/events",
        headers=edge_headers(credential),
        json=_event_payload(camera_id),
    )
    assert response.status_code == 200, response.text
    return uuid.UUID(response.json()["data"]["event"]["id"])


def test_edge_event_ingestion_idempotency_staff_review_and_audit(
    client: TestClient, app_schema: None
) -> None:
    _owner_id, organization_id = register_owner(client, email="owner@events.example.com")
    _device_id, credential, camera_id = _pair_camera(client)

    first = client.post(
        "/api/v1/edge/events",
        headers=edge_headers(credential),
        json=_event_payload(camera_id),
    )
    duplicate = client.post(
        "/api/v1/edge/events",
        headers=edge_headers(credential),
        json=_event_payload(camera_id),
    )
    event_id = uuid.UUID(first.json()["data"]["event"]["id"])
    listed = client.get("/api/v1/events", params={"event_type": "intrusion"})
    acknowledged = client.post(
        f"/api/v1/events/{event_id}/acknowledge",
        headers=csrf_headers(client),
        json={"note": "Review started"},
    )
    false_positive = client.post(
        f"/api/v1/events/{event_id}/false-positive",
        headers=csrf_headers(client),
        json={"reason_code": "simulation", "note": "Controlled local test"},
    )

    assert first.status_code == 200
    assert first.json()["data"]["ingestion_status"] == "created"
    assert duplicate.json()["data"]["ingestion_status"] == "duplicate"
    assert duplicate.json()["data"]["event"]["id"] == str(event_id)
    assert listed.status_code == 200
    assert listed.json()["data"][0]["status"] == "new"
    assert acknowledged.json()["data"]["status"] == "acknowledged"
    assert false_positive.json()["data"]["status"] == "false_positive"

    session: Session = get_session_factory()()
    try:
        actions = set(
            session.scalars(
                select(AuditLog.action).where(AuditLog.organization_id == organization_id)
            )
        )
        assert {"event_acknowledged", "event_marked_false_positive"} <= actions
    finally:
        session.close()


def test_event_access_is_tenant_scoped_and_staff_actions_are_rbac_protected(
    client: TestClient, app_schema: None
) -> None:
    _owner_id, organization_id = register_owner(
        client, email="owner@events-rbac.example.com", slug="events-rbac"
    )
    _device_id, credential, camera_id = _pair_camera(client)
    event_id = _ingest_event(client, credential, camera_id)

    viewer_email = "viewer@events-rbac.example.com"
    add_staff_user(organization_id, email=viewer_email, role=UserRole.VIEWER)
    login(client, email=viewer_email, organization_slug="events-rbac")
    read = client.get(f"/api/v1/events/{event_id}")
    mutate = client.post(
        f"/api/v1/events/{event_id}/acknowledge",
        headers=csrf_headers(client),
        json={"note": "Viewer attempt"},
    )

    other = TestClient(client.app)
    register_owner(other, email="owner@events-other.example.com", slug="events-other")
    cross_tenant = other.get(f"/api/v1/events/{event_id}")

    assert read.status_code == 200
    assert mutate.status_code == 403
    assert cross_tenant.status_code == 404


def test_event_ingestion_rejects_unsupported_and_unsafe_payloads(
    client: TestClient, app_schema: None
) -> None:
    register_owner(client, email="owner@events-validation.example.com")
    _device_id, credential, camera_id = _pair_camera(client)

    unsupported = _event_payload(camera_id)
    unsupported["event_type"] = "camera_offline"
    unsafe = _event_payload(camera_id, edge_event_id="evt-unsafe")
    unsafe["organization_id"] = str(uuid.uuid4())
    unsafe["metadata"] = {"simulated": True, "source": "edge_simulator", "token": "secret"}

    unsupported_response = client.post(
        "/api/v1/edge/events",
        headers=edge_headers(credential),
        json=unsupported,
    )
    unsafe_response = client.post(
        "/api/v1/edge/events",
        headers=edge_headers(credential),
        json=unsafe,
    )

    assert unsupported_response.status_code == 422
    assert unsafe_response.status_code == 422


def test_event_media_upload_completion_and_access_are_authorization_checked(
    client: TestClient, app_schema: None
) -> None:
    storage = FakeObjectStorage()
    app = cast(Any, client.app)
    app.dependency_overrides[get_object_storage] = lambda: storage
    try:
        register_owner(client, email="owner@events-media.example.com")
        _device_id, credential, camera_id = _pair_camera(client)
        event_id = _ingest_event(client, credential, camera_id)

        upload = client.post(
            f"/api/v1/edge/events/{event_id}/media/uploads",
            headers=edge_headers(credential),
            json={
                "media_type": "snapshot",
                "content_type": "image/jpeg",
                "expected_size_bytes": 1234,
            },
        )
        media_id = uuid.UUID(upload.json()["data"]["id"])
        completed = client.post(
            f"/api/v1/edge/events/{event_id}/media/{media_id}/complete",
            headers=edge_headers(credential),
            json={"checksum": "sha256:test"},
        )
        access = client.get(f"/api/v1/events/{event_id}/media/{media_id}/access")

        assert upload.status_code == 201
        assert credential not in upload.text
        assert completed.status_code == 200
        assert completed.json()["data"]["upload_status"] == "uploaded"
        assert access.status_code == 200
        assert access.json()["data"]["access_url"].startswith("https://storage.local/read/")
    finally:
        app.dependency_overrides.pop(get_object_storage, None)
