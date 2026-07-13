from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.enums import UserRole
from app.db.models import AuditLog, Camera
from app.db.session import get_session_factory
from tests.helpers import add_staff_user, csrf_headers, login, register_owner
from tests.test_edge_pairing import create_pairing_code, edge_headers, pair_device


def _create_camera(
    client: TestClient, edge_device_id: uuid.UUID, name: str = "Gate 1"
) -> uuid.UUID:
    response = client.post(
        "/api/v1/cameras",
        headers=csrf_headers(client),
        json={
            "edge_device_id": str(edge_device_id),
            "name": name,
            "location_name": "Main Gate",
            "manufacturer": "SafeCam",
            "model": "SC-100",
            "serial_fingerprint": "serial-fp-1",
        },
    )
    assert response.status_code == 201, response.text
    return uuid.UUID(response.json()["data"]["id"])


def test_admin_camera_create_list_update_deactivate_reactivate_and_audit(
    client: TestClient, app_schema: None
) -> None:
    _owner_id, organization_id = register_owner(client, email="owner@camera.example.com")
    _code_id, raw_code = create_pairing_code(client)
    device_id, _credential = pair_device(client, raw_code)

    camera_id = _create_camera(client, device_id)
    listed = client.get("/api/v1/cameras", params={"search": "Gate", "enabled": True})
    updated = client.patch(
        f"/api/v1/cameras/{camera_id}",
        headers=csrf_headers(client),
        json={"name": "Gate 1 Updated", "location_name": "North Gate"},
    )
    deactivated = client.post(
        f"/api/v1/cameras/{camera_id}/deactivate", headers=csrf_headers(client)
    )
    reactivated = client.post(
        f"/api/v1/cameras/{camera_id}/reactivate", headers=csrf_headers(client)
    )

    assert listed.status_code == 200
    assert len(listed.json()["data"]) == 1
    assert updated.status_code == 200
    assert updated.json()["data"]["name"] == "Gate 1 Updated"
    assert deactivated.json()["data"]["status"] == "disabled"
    assert reactivated.json()["data"]["status"] == "pending"

    session: Session = get_session_factory()()
    try:
        actions = set(
            session.scalars(
                select(AuditLog.action).where(AuditLog.organization_id == organization_id)
            )
        )
        assert {
            "camera_created",
            "camera_updated",
            "camera_deactivated",
            "camera_reactivated",
        } <= actions
    finally:
        session.close()


def test_camera_assignment_rejects_revoked_and_cross_tenant_edge_devices(
    client: TestClient, app_schema: None
) -> None:
    register_owner(client, email="owner@camera-assignment.example.com", slug="camera-assignment")
    _code_id, raw_code = create_pairing_code(client)
    device_id, _credential = pair_device(client, raw_code)
    client.post(f"/api/v1/edge-devices/{device_id}/revoke", headers=csrf_headers(client))

    revoked = client.post(
        "/api/v1/cameras",
        headers=csrf_headers(client),
        json={"edge_device_id": str(device_id), "name": "Revoked Device Camera"},
    )

    other = TestClient(client.app)
    register_owner(other, email="owner@camera-other.example.com", slug="camera-other")
    _other_code_id, other_code = create_pairing_code(other)
    other_device_id, _other_credential = pair_device(other, other_code)
    login(
        client, email="owner@camera-assignment.example.com", organization_slug="camera-assignment"
    )
    cross_tenant = client.post(
        "/api/v1/cameras",
        headers=csrf_headers(client),
        json={"edge_device_id": str(other_device_id), "name": "Foreign Device Camera"},
    )

    assert revoked.status_code == 404
    assert cross_tenant.status_code == 404


def test_operator_and_viewer_can_read_but_cannot_mutate_cameras(
    client: TestClient, app_schema: None
) -> None:
    _owner_id, organization_id = register_owner(
        client,
        email="owner@camera-rbac.example.com",
        slug="camera-rbac",
    )
    _code_id, raw_code = create_pairing_code(client)
    device_id, _credential = pair_device(client, raw_code)
    camera_id = _create_camera(client, device_id)

    for role in (UserRole.OPERATOR, UserRole.VIEWER):
        email = f"{role.value}@camera-rbac.example.com"
        add_staff_user(organization_id, email=email, role=role)
        login(client, email=email, organization_slug="camera-rbac")

        read = client.get(f"/api/v1/cameras/{camera_id}")
        mutate = client.patch(
            f"/api/v1/cameras/{camera_id}",
            headers=csrf_headers(client),
            json={"name": f"{role.value} rename"},
        )

        assert read.status_code == 200
        assert mutate.status_code == 403


def test_camera_requests_reject_credentials_and_require_csrf(
    client: TestClient, app_schema: None
) -> None:
    register_owner(client, email="owner@camera-secret.example.com")
    _code_id, raw_code = create_pairing_code(client)
    device_id, _credential = pair_device(client, raw_code)

    missing_csrf = client.post(
        "/api/v1/cameras", json={"edge_device_id": str(device_id), "name": "No CSRF"}
    )
    unsafe = client.post(
        "/api/v1/cameras",
        headers=csrf_headers(client),
        json={
            "edge_device_id": str(device_id),
            "name": "Unsafe",
            "rtsp_url": "rtsp://user:pass@10.0.0.2/stream",
        },
    )

    assert missing_csrf.status_code == 403
    assert unsafe.status_code == 422


def test_zone_validation_config_revision_and_edge_config_isolation(
    client: TestClient, app_schema: None
) -> None:
    register_owner(client, email="owner@zone.example.com")
    _code_id, raw_code = create_pairing_code(client)
    device_id, credential = pair_device(client, raw_code)
    _other_code_id, other_raw_code = create_pairing_code(client)
    _other_device_id, other_credential = pair_device(client, other_raw_code, display_name="Other")
    camera_id = _create_camera(client, device_id)

    zero_area = client.post(
        f"/api/v1/cameras/{camera_id}/zones",
        headers=csrf_headers(client),
        json={
            "name": "Bad",
            "zone_type": "restricted",
            "normalized_polygon": [
                {"x": 0.1, "y": 0.1},
                {"x": 0.2, "y": 0.2},
                {"x": 0.3, "y": 0.3},
            ],
        },
    )
    created = client.post(
        f"/api/v1/cameras/{camera_id}/zones",
        headers=csrf_headers(client),
        json={
            "name": "Restricted",
            "zone_type": "restricted",
            "normalized_polygon": [
                {"x": 0.1, "y": 0.1},
                {"x": 0.8, "y": 0.1},
                {"x": 0.8, "y": 0.8},
            ],
        },
    )
    crowd = client.post(
        f"/api/v1/cameras/{camera_id}/zones",
        headers=csrf_headers(client),
        json={
            "name": "Crowd",
            "zone_type": "crowd",
            "normalized_polygon": [
                {"x": 0.2, "y": 0.2},
                {"x": 0.7, "y": 0.2},
                {"x": 0.7, "y": 0.7},
            ],
        },
    )
    config = client.get("/api/v1/edge/config", headers=edge_headers(credential))
    unchanged = client.get(
        "/api/v1/edge/config",
        headers=edge_headers(credential),
        params={"since_version": config.json()["data"]["config_revision"]},
    )
    other_config = client.get("/api/v1/edge/config", headers=edge_headers(other_credential))

    assert zero_area.status_code == 422
    assert created.status_code == 201
    assert crowd.status_code == 201
    assert len(config.json()["data"]["cameras"]) == 1
    assert {zone["zone_type"] for zone in config.json()["data"]["cameras"][0]["zones"]} == {
        "restricted",
        "crowd",
    }
    assert unchanged.json()["data"]["unchanged"] is True
    assert other_config.json()["data"]["cameras"] == []


def test_edge_health_batch_idempotency_cross_device_rejection_and_stale_offline(
    client: TestClient, app_schema: None
) -> None:
    register_owner(client, email="owner@health.example.com")
    _code_id, raw_code = create_pairing_code(client)
    device_id, credential = pair_device(client, raw_code)
    _other_code_id, other_raw_code = create_pairing_code(client)
    _other_device_id, other_credential = pair_device(client, other_raw_code, display_name="Other")
    camera_id = _create_camera(client, device_id)
    report_id = uuid.uuid4()

    valid = client.post(
        "/api/v1/edge/cameras/health",
        headers=edge_headers(credential),
        json={
            "reports": [
                {
                    "report_id": str(report_id),
                    "camera_id": str(camera_id),
                    "status": "online",
                    "observed_fps": 25.0,
                    "latency_ms": 80,
                    "packet_loss_percent": 0.0,
                }
            ]
        },
    )
    duplicate = client.post(
        "/api/v1/edge/cameras/health",
        headers=edge_headers(credential),
        json={
            "reports": [
                {"report_id": str(report_id), "camera_id": str(camera_id), "status": "online"}
            ]
        },
    )
    cross_device = client.post(
        "/api/v1/edge/cameras/health",
        headers=edge_headers(other_credential),
        json={
            "reports": [
                {"report_id": str(uuid.uuid4()), "camera_id": str(camera_id), "status": "online"}
            ]
        },
    )
    unsafe = client.post(
        "/api/v1/edge/cameras/health",
        headers=edge_headers(credential),
        json={
            "reports": [
                {
                    "report_id": str(uuid.uuid4()),
                    "camera_id": str(camera_id),
                    "status": "error",
                    "error_summary": "rtsp://admin:password@10.0.0.1/stream failed",
                }
            ]
        },
    )

    assert valid.status_code == 200
    assert valid.json()["data"]["accepted_count"] == 1
    assert duplicate.json()["data"]["results"][0]["status"] == "duplicate"
    assert cross_device.json()["data"]["results"][0]["accepted"] is False
    assert unsafe.status_code == 200
    assert "rtsp://" not in client.get(f"/api/v1/cameras/{camera_id}/health").text

    session: Session = get_session_factory()()
    try:
        camera = session.get(Camera, camera_id)
        assert camera is not None
        camera.last_health_report_at = datetime.now(UTC) - timedelta(hours=1)
        session.commit()
    finally:
        session.close()

    stale = client.get(f"/api/v1/cameras/{camera_id}")
    deactivated = client.post(
        f"/api/v1/cameras/{camera_id}/deactivate", headers=csrf_headers(client)
    )
    config_after_deactivate = client.get("/api/v1/edge/config", headers=edge_headers(credential))

    assert stale.json()["data"]["status"] == "offline"
    assert deactivated.json()["data"]["status"] == "disabled"
    assert config_after_deactivate.json()["data"]["cameras"] == []


def test_cross_tenant_camera_access_returns_404(client: TestClient, app_schema: None) -> None:
    register_owner(client, email="owner@tenant-a.example.com", slug="tenant-a")
    _code_id, raw_code = create_pairing_code(client)
    device_id, _credential = pair_device(client, raw_code)
    camera_id = _create_camera(client, device_id)

    other = TestClient(client.app)
    register_owner(other, email="owner@tenant-b.example.com", slug="tenant-b")

    response = other.get(f"/api/v1/cameras/{camera_id}")
    assert response.status_code == 404
