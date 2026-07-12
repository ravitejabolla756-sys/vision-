from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qs, urlparse

from fastapi.testclient import TestClient
from pytest import MonkeyPatch
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import reset_settings_cache
from app.core.security import verify_secret
from app.db.enums import UserRole, UserStatus
from app.db.models import AuditLog, StaffInvitation, User
from app.db.session import get_session_factory
from tests.helpers import add_staff_user, csrf_headers, login, register_owner


def create_invitation(
    client: TestClient,
    *,
    email: str,
    role: str = "operator",
) -> tuple[dict[str, object], str]:
    response = client.post(
        "/api/v1/staff/invitations",
        headers=csrf_headers(client),
        json={"email": email, "role": role},
    )
    assert response.status_code == 201
    data = response.json()["data"]
    invitation_url = data["invitation_url"]
    token = parse_qs(urlparse(invitation_url).query)["invitation_token"][0]
    return data, token


def acceptance_payload(token: str) -> dict[str, str]:
    return {
        "token": token,
        "password": "Accepted1",
        "first_name": "Invited",
        "last_name": "Staff",
        "phone": "+91-555-0101",
    }


def test_invitation_creation_hashes_token_and_creates_audit_log(
    client: TestClient, app_schema: None
) -> None:
    owner_id, organization_id = register_owner(
        client,
        organization_name="Invite School",
        email="owner@invite.example.com",
    )

    data, token = create_invitation(
        client,
        email="operator@invite.example.com",
        role="operator",
    )

    assert data["organization_id"] == str(organization_id)
    assert data["status"] == "pending"
    expires_at = data["expires_at"]
    assert isinstance(expires_at, str) and expires_at.endswith("Z")
    assert "token_hash" not in data
    assert "password" not in str(data).lower()

    invitation_id_raw, secret = token.split(".", maxsplit=1)
    session: Session = get_session_factory()()
    try:
        invitation = session.get(StaffInvitation, uuid.UUID(invitation_id_raw))
        assert invitation is not None
        assert invitation.token_hash != token
        assert verify_secret(secret, invitation.token_hash)
        audit = session.scalar(
            select(AuditLog).where(
                AuditLog.action == "staff_invitation_created",
                AuditLog.entity_id == invitation.id,
            )
        )
        assert audit is not None
        assert audit.organization_id == organization_id
        assert audit.user_id == owner_id
        assert token not in str(audit.audit_metadata)
    finally:
        session.close()


def test_invitation_list_is_paginated_and_never_exposes_token_hash(
    client: TestClient, app_schema: None
) -> None:
    register_owner(client, email="owner@invite-list.example.com")
    for index in range(3):
        create_invitation(client, email=f"staff-{index}@invite-list.example.com")

    first = client.get("/api/v1/staff/invitations", params={"limit": 2})
    assert first.status_code == 200
    first_body = first.json()
    assert len(first_body["data"]) == 2
    assert first_body["pagination"]["has_more"] is True
    assert all("token_hash" not in row for row in first_body["data"])
    assert all("invitation_url" not in row for row in first_body["data"])

    second = client.get(
        "/api/v1/staff/invitations",
        params={"limit": 2, "cursor": first_body["pagination"]["next_cursor"]},
    )
    assert second.status_code == 200
    assert len(first_body["data"] + second.json()["data"]) == 3


def test_invitation_acceptance_creates_staff_in_same_transaction(
    client: TestClient, app_schema: None
) -> None:
    _owner_id, organization_id = register_owner(
        client,
        organization_name="Accept School",
        email="owner@accept.example.com",
    )
    data, token = create_invitation(client, email="viewer@accept.example.com", role="viewer")
    client.cookies.clear()

    response = client.post(
        "/api/v1/auth/invitations/accept",
        json=acceptance_payload(token),
    )

    assert response.status_code == 201
    staff = response.json()["data"]["staff"]
    assert staff["organization_id"] == str(organization_id)
    assert staff["role"] == "viewer"
    assert staff["status"] == "active"
    assert "password_hash" not in response.text
    assert token not in response.text

    session: Session = get_session_factory()()
    try:
        invitation_id = data["id"]
        assert isinstance(invitation_id, str)
        invitation = session.get(StaffInvitation, uuid.UUID(invitation_id))
        user = session.scalar(
            select(User).where(
                User.organization_id == organization_id,
                func.lower(User.email) == "viewer@accept.example.com",
            )
        )
        assert invitation is not None and invitation.accepted_at is not None
        assert user is not None
        assert user.password_hash != "Accepted1"
        assert verify_secret("Accepted1", user.password_hash)
        audit = session.scalar(
            select(AuditLog).where(
                AuditLog.action == "staff_invitation_accepted",
                AuditLog.entity_id == invitation.id,
            )
        )
        assert audit is not None
    finally:
        session.close()


def test_invitation_can_reactivate_disabled_staff(client: TestClient, app_schema: None) -> None:
    _owner_id, organization_id = register_owner(
        client,
        organization_name="Reactivate Invite School",
        email="owner@reactivate-invite.example.com",
    )
    user_id = add_staff_user(
        organization_id,
        email="disabled@reactivate-invite.example.com",
        role=UserRole.VIEWER,
        status=UserStatus.DISABLED,
    )
    _data, token = create_invitation(
        client,
        email="disabled@reactivate-invite.example.com",
        role="operator",
    )
    client.cookies.clear()

    response = client.post(
        "/api/v1/auth/invitations/accept",
        json=acceptance_payload(token),
    )

    assert response.status_code == 200
    assert response.json()["data"]["staff"]["id"] == str(user_id)
    assert response.json()["data"]["staff"]["role"] == "operator"


def test_expired_invitation_is_rejected(client: TestClient, app_schema: None) -> None:
    register_owner(client, email="owner@expired.example.com")
    data, token = create_invitation(client, email="staff@expired.example.com")
    session: Session = get_session_factory()()
    try:
        invitation_id = data["id"]
        assert isinstance(invitation_id, str)
        invitation = session.get(StaffInvitation, uuid.UUID(invitation_id))
        assert invitation is not None
        invitation.created_at = datetime.now(UTC) - timedelta(days=2)
        invitation.expires_at = datetime.now(UTC) - timedelta(days=1)
        session.commit()
    finally:
        session.close()
    client.cookies.clear()

    response = client.post(
        "/api/v1/auth/invitations/accept",
        json=acceptance_payload(token),
    )

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "INVITATION_EXPIRED"


def test_revoked_invitation_is_rejected(client: TestClient, app_schema: None) -> None:
    register_owner(client, email="owner@revoked.example.com")
    data, token = create_invitation(client, email="staff@revoked.example.com")

    revoke = client.post(
        f"/api/v1/staff/invitations/{data['id']}/revoke",
        headers=csrf_headers(client),
    )
    assert revoke.status_code == 200
    assert revoke.json()["data"]["status"] == "revoked"
    client.cookies.clear()

    response = client.post(
        "/api/v1/auth/invitations/accept",
        json=acceptance_payload(token),
    )

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "INVITATION_REVOKED"


def test_reused_invitation_is_rejected(client: TestClient, app_schema: None) -> None:
    register_owner(client, email="owner@reused.example.com")
    _data, token = create_invitation(client, email="staff@reused.example.com")
    client.cookies.clear()
    first = client.post(
        "/api/v1/auth/invitations/accept",
        json=acceptance_payload(token),
    )
    assert first.status_code == 201

    second = client.post(
        "/api/v1/auth/invitations/accept",
        json=acceptance_payload(token),
    )

    assert second.status_code == 409
    assert second.json()["error"]["code"] == "INVITATION_ALREADY_ACCEPTED"


def test_invalid_invitation_token_is_rejected(client: TestClient, app_schema: None) -> None:
    response = client.post(
        "/api/v1/auth/invitations/accept",
        json=acceptance_payload("not-a-valid-invitation-token-value"),
    )

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "INVITATION_INVALID"


def test_cross_organization_invitation_revoke_returns_404(
    client: TestClient, app_schema: None
) -> None:
    register_owner(
        client,
        organization_name="First Invite School",
        email="owner@first-invite.example.com",
    )
    other_client = TestClient(client.app)
    register_owner(
        other_client,
        organization_name="Second Invite School",
        email="owner@second-invite.example.com",
    )
    foreign_data, _token = create_invitation(
        other_client,
        email="staff@second-invite.example.com",
    )

    own_list = client.get("/api/v1/staff/invitations")
    assert own_list.status_code == 200
    assert all(row["id"] != foreign_data["id"] for row in own_list.json()["data"])

    response = client.post(
        f"/api/v1/staff/invitations/{foreign_data['id']}/revoke",
        headers=csrf_headers(client),
    )

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "INVITATION_NOT_FOUND"


def test_operator_cannot_create_invitation(client: TestClient, app_schema: None) -> None:
    _owner_id, organization_id = register_owner(
        client,
        organization_name="Invite RBAC School",
        email="owner@invite-rbac.example.com",
        slug="invite-rbac-school",
    )
    add_staff_user(
        organization_id,
        email="operator@invite-rbac.example.com",
        role=UserRole.OPERATOR,
    )
    login(
        client,
        email="operator@invite-rbac.example.com",
        organization_slug="invite-rbac-school",
    )

    response = client.post(
        "/api/v1/staff/invitations",
        headers=csrf_headers(client),
        json={"email": "new@invite-rbac.example.com", "role": "viewer"},
    )

    assert response.status_code == 403


def test_invitation_rejects_owner_role(client: TestClient, app_schema: None) -> None:
    register_owner(client, email="owner@role-guard.example.com")

    response = client.post(
        "/api/v1/staff/invitations",
        headers=csrf_headers(client),
        json={"email": "new@role-guard.example.com", "role": "owner"},
    )

    assert response.status_code == 422


def test_production_invitation_response_never_exposes_raw_token(
    client: TestClient,
    app_schema: None,
    monkeypatch: MonkeyPatch,
) -> None:
    register_owner(client, email="owner@production-invite.example.com")
    monkeypatch.setenv("VISIONGUARD_ENV", "production")
    reset_settings_cache()

    response = client.post(
        "/api/v1/staff/invitations",
        headers=csrf_headers(client),
        json={"email": "staff@production-invite.example.com", "role": "viewer"},
    )

    assert response.status_code == 201
    assert response.json()["data"].get("invitation_url") is None
    assert "token_hash" not in response.text
