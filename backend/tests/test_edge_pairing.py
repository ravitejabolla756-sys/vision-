from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.enums import UserRole
from app.db.models import AuditLog, EdgeDevice, EdgePairingCode
from app.db.session import get_session_factory
from tests.helpers import add_staff_user, csrf_headers, login, register_owner


def create_pairing_code(client: TestClient) -> tuple[uuid.UUID, str]:
    response = client.post(
        "/api/v1/edge-devices/pairing-codes",
        headers=csrf_headers(client),
    )
    assert response.status_code == 201
    data = response.json()["data"]
    return uuid.UUID(data["id"]), data["code"]


def pair_device(
    client: TestClient,
    pairing_code: str,
    *,
    display_name: str = "Hallway Edge",
) -> tuple[uuid.UUID, str]:
    response = client.post(
        "/api/v1/edge/pair",
        json={
            "pairing_code": pairing_code,
            "display_name": display_name,
            "agent_version": "0.1.0",
            "platform": "windows",
            "hostname": "school-edge-01",
        },
    )
    assert response.status_code == 201
    data = response.json()["data"]
    return uuid.UUID(data["device_id"]), data["credential"]


def edge_headers(credential: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {credential}"}


def test_admin_creates_single_use_pairing_code_and_pairing_is_audited(
    client: TestClient, app_schema: None
) -> None:
    owner_id, organization_id = register_owner(client, email="owner@edge-create.example.com")

    pairing_code_id, raw_code = create_pairing_code(client)
    device_id, credential = pair_device(client, raw_code)
    reused = client.post(
        "/api/v1/edge/pair",
        json={"pairing_code": raw_code, "display_name": "Replay"},
    )

    assert reused.status_code == 409
    assert credential.startswith(f"{device_id}.")

    session: Session = get_session_factory()()
    try:
        code = session.get(EdgePairingCode, pairing_code_id)
        device = session.get(EdgeDevice, device_id)
        assert code is not None and code.used_at is not None
        assert code.organization_id == organization_id
        assert code.created_by_user_id == owner_id
        assert code.code_hash not in raw_code
        assert device is not None
        assert device.credential_hash is not None
        assert device.credential_hash not in credential
        assert device.paired_by_user_id == owner_id
        actions = set(
            session.scalars(
                select(AuditLog.action).where(AuditLog.organization_id == organization_id)
            )
        )
        assert {"edge_pairing_code_created", "edge_device_paired"} <= actions
    finally:
        session.close()


@pytest.mark.parametrize("role", [UserRole.OPERATOR, UserRole.VIEWER])
def test_operator_and_viewer_cannot_create_pairing_codes(
    client: TestClient, app_schema: None, role: UserRole
) -> None:
    _owner_id, organization_id = register_owner(
        client,
        email="owner@edge-rbac.example.com",
        slug="edge-rbac",
    )
    email = f"{role.value}@edge-rbac.example.com"
    add_staff_user(organization_id, email=email, role=role)
    login(client, email=email, organization_slug="edge-rbac")

    response = client.post(
        "/api/v1/edge-devices/pairing-codes",
        headers=csrf_headers(client),
    )

    assert response.status_code == 403


def test_pairing_code_expiry_revocation_and_invalid_code_rejection(
    client: TestClient, app_schema: None
) -> None:
    register_owner(client, email="owner@edge-invalid.example.com")
    expired_id, expired_code = create_pairing_code(client)
    revoked_id, revoked_code = create_pairing_code(client)

    session: Session = get_session_factory()()
    try:
        expired = session.get(EdgePairingCode, expired_id)
        assert expired is not None
        expired.created_at = datetime.now(UTC) - timedelta(hours=2)
        expired.expires_at = datetime.now(UTC) - timedelta(hours=1)
        session.commit()
    finally:
        session.close()

    revoke = client.post(
        f"/api/v1/edge-devices/pairing-codes/{revoked_id}/revoke",
        headers=csrf_headers(client),
    )
    expired_response = client.post(
        "/api/v1/edge/pair",
        json={"pairing_code": expired_code, "display_name": "Expired"},
    )
    revoked_response = client.post(
        "/api/v1/edge/pair",
        json={"pairing_code": revoked_code, "display_name": "Revoked"},
    )
    invalid_response = client.post(
        "/api/v1/edge/pair",
        json={"pairing_code": f"{uuid.uuid4()}.{'x' * 43}", "display_name": "Invalid"},
    )

    assert revoke.status_code == 200
    assert expired_response.status_code == 400
    assert expired_response.json()["error"]["code"] == "PAIRING_CODE_EXPIRED"
    assert revoked_response.status_code == 400
    assert revoked_response.json()["error"]["code"] == "PAIRING_CODE_REVOKED"
    assert invalid_response.status_code == 400
    assert invalid_response.json()["error"]["code"] == "PAIRING_CODE_INVALID"


def test_device_authentication_heartbeat_and_dynamic_offline_status(
    client: TestClient, app_schema: None
) -> None:
    register_owner(client, email="owner@edge-heartbeat.example.com")
    _code_id, raw_code = create_pairing_code(client)
    device_id, credential = pair_device(client, raw_code)

    me = client.get("/api/v1/edge/me", headers=edge_headers(credential))
    heartbeat = client.post(
        "/api/v1/edge/heartbeat",
        headers=edge_headers(credential),
        json={
            "agent_version": "0.1.1",
            "platform": "linux",
            "hostname": "edge-one",
            "uptime_seconds": 600,
            "queue_depth": 2,
            "health_status": "healthy",
        },
    )
    online = client.get(f"/api/v1/edge-devices/{device_id}")

    assert me.status_code == 200
    assert "credential" not in me.json()["data"]
    assert "credential_hash" not in me.json()["data"]
    assert heartbeat.status_code == 200
    assert heartbeat.json()["data"]["status"] == "online"
    assert heartbeat.json()["data"]["acknowledged_at"].endswith("Z")
    assert online.json()["data"]["status"] == "online"
    assert online.json()["data"]["queue_depth"] == 2

    session: Session = get_session_factory()()
    try:
        device = session.get(EdgeDevice, device_id)
        assert device is not None
        device.last_heartbeat_at = datetime.now(UTC) - timedelta(hours=1)
        session.commit()
    finally:
        session.close()

    offline = client.get(f"/api/v1/edge-devices/{device_id}")
    assert offline.status_code == 200
    assert offline.json()["data"]["status"] == "offline"


def test_invalid_rotated_and_revoked_credentials_are_rejected(
    client: TestClient, app_schema: None
) -> None:
    register_owner(client, email="owner@edge-credential.example.com")
    _code_id, raw_code = create_pairing_code(client)
    device_id, credential = pair_device(client, raw_code)

    invalid = client.get(
        "/api/v1/edge/me",
        headers=edge_headers(f"{device_id}.invalid-secret"),
    )
    rotated = client.post(
        f"/api/v1/edge-devices/{device_id}/rotate-credential",
        headers=csrf_headers(client),
    )
    new_credential = rotated.json()["data"]["credential"]
    old_after_rotation = client.get("/api/v1/edge/me", headers=edge_headers(credential))
    new_after_rotation = client.get("/api/v1/edge/me", headers=edge_headers(new_credential))
    revoked = client.post(
        f"/api/v1/edge-devices/{device_id}/revoke",
        headers=csrf_headers(client),
    )
    after_revocation = client.get("/api/v1/edge/me", headers=edge_headers(new_credential))

    assert invalid.status_code == 401
    assert rotated.status_code == 200
    assert old_after_rotation.status_code == 401
    assert new_after_rotation.status_code == 200
    assert revoked.status_code == 200
    assert revoked.json()["data"]["status"] == "revoked"
    assert after_revocation.status_code == 401


def test_device_lists_are_paginated_visible_to_viewers_and_tenant_isolated(
    client: TestClient, app_schema: None
) -> None:
    _owner_id, organization_id = register_owner(
        client,
        email="owner@edge-list.example.com",
        slug="edge-list",
    )
    own_devices: list[uuid.UUID] = []
    for index in range(3):
        _code_id, raw_code = create_pairing_code(client)
        device_id, _credential = pair_device(client, raw_code, display_name=f"Edge {index}")
        own_devices.append(device_id)

    other_client = TestClient(client.app)
    register_owner(
        other_client,
        email="owner@edge-other.example.com",
        slug="edge-other",
    )
    _other_code_id, other_code = create_pairing_code(other_client)
    foreign_device_id, _foreign_credential = pair_device(other_client, other_code)

    viewer_email = "viewer@edge-list.example.com"
    add_staff_user(organization_id, email=viewer_email, role=UserRole.VIEWER)
    login(client, email=viewer_email, organization_slug="edge-list")

    first = client.get("/api/v1/edge-devices", params={"limit": 2})
    second = client.get(
        "/api/v1/edge-devices",
        params={"limit": 2, "cursor": first.json()["pagination"]["next_cursor"]},
    )
    foreign = client.get(f"/api/v1/edge-devices/{foreign_device_id}")

    rows = first.json()["data"] + second.json()["data"]
    assert first.status_code == 200
    assert len(rows) == 3
    assert {uuid.UUID(row["id"]) for row in rows} == set(own_devices)
    assert foreign.status_code == 404


def test_mutations_require_csrf_and_reject_organization_injection(
    client: TestClient, app_schema: None
) -> None:
    register_owner(client, email="owner@edge-csrf.example.com")
    missing_csrf = client.post("/api/v1/edge-devices/pairing-codes")
    _code_id, raw_code = create_pairing_code(client)

    unsafe_pair = client.post(
        "/api/v1/edge/pair",
        json={
            "pairing_code": raw_code,
            "display_name": "Unsafe",
            "organization_id": str(uuid.uuid4()),
        },
    )

    assert missing_csrf.status_code == 403
    assert unsafe_pair.status_code == 422


def test_normal_responses_and_audits_never_leak_secrets_or_hashes(
    client: TestClient, app_schema: None
) -> None:
    _owner_id, organization_id = register_owner(client, email="owner@edge-leak.example.com")
    _code_id, raw_code = create_pairing_code(client)
    device_id, credential = pair_device(client, raw_code)

    code_list = client.get("/api/v1/edge-devices/pairing-codes")
    device_detail = client.get(f"/api/v1/edge-devices/{device_id}")

    combined = code_list.text + device_detail.text
    assert raw_code not in combined
    assert credential not in combined
    assert "code_hash" not in combined
    assert "credential_hash" not in combined

    session: Session = get_session_factory()()
    try:
        audits = list(
            session.scalars(select(AuditLog).where(AuditLog.organization_id == organization_id))
        )
        serialized_metadata = repr([audit.audit_metadata for audit in audits])
        assert raw_code not in serialized_metadata
        assert credential not in serialized_metadata
        assert "credential_hash" not in serialized_metadata
        assert "authorization" not in serialized_metadata.lower()
    finally:
        session.close()
