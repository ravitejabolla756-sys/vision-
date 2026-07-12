from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.enums import UserRole, UserStatus
from app.db.models import AuditLog, RefreshToken, User
from app.db.session import get_session_factory
from tests.helpers import add_staff_user, csrf_headers, login, register_owner


def test_current_organization_requires_authentication(client: TestClient, app_schema: None) -> None:
    response = client.get("/api/v1/organizations/current")

    assert response.status_code == 401
    assert response.json()["error"]["request_id"]


def test_all_roles_can_view_current_organization(client: TestClient, app_schema: None) -> None:
    _owner_id, organization_id = register_owner(
        client,
        organization_name="View School",
        email="owner@view.example.com",
        slug="view-school",
    )
    add_staff_user(
        organization_id,
        email="viewer@view.example.com",
        role=UserRole.VIEWER,
    )
    login(client, email="viewer@view.example.com", organization_slug="view-school")

    response = client.get("/api/v1/organizations/current")

    assert response.status_code == 200
    assert response.json()["data"]["id"] == str(organization_id)


def test_owner_updates_organization_and_creates_audit_log(
    client: TestClient, app_schema: None
) -> None:
    owner_id, organization_id = register_owner(
        client,
        organization_name="Update School",
        email="owner@update.example.com",
    )

    response = client.patch(
        "/api/v1/organizations/current",
        headers=csrf_headers(client),
        json={
            "name": "Updated School",
            "phone": "+91-555-0100",
            "address": "12 Pilot Road",
            "city": "Hyderabad",
            "state": "Telangana",
            "country": "in",
            "timezone": "Asia/Kolkata",
            "language": "en-IN",
        },
    )

    assert response.status_code == 200
    body = response.json()
    assert body["data"]["name"] == "Updated School"
    assert body["data"]["country"] == "IN"
    assert body["data"]["language"] == "en-IN"
    assert body["data"]["created_at"].endswith("Z")
    assert "plan" not in body["data"]
    assert "subscription_status" not in body["data"]

    session: Session = get_session_factory()()
    try:
        audit = session.scalar(select(AuditLog).where(AuditLog.action == "organization_updated"))
        assert audit is not None
        assert audit.organization_id == organization_id
        assert audit.user_id == owner_id
        changed_fields = (audit.audit_metadata or {}).get("fields")
        assert isinstance(changed_fields, list)
        assert "organization_id" not in changed_fields
    finally:
        session.close()


@pytest.mark.parametrize("role", [UserRole.OPERATOR, UserRole.VIEWER])
def test_operator_and_viewer_cannot_update_organization(
    client: TestClient, app_schema: None, role: UserRole
) -> None:
    _owner_id, organization_id = register_owner(
        client,
        organization_name="RBAC School",
        email="owner@rbac.example.com",
        slug="rbac-school",
    )
    email = f"{role.value}@rbac.example.com"
    add_staff_user(organization_id, email=email, role=role)
    login(client, email=email, organization_slug="rbac-school")

    response = client.patch(
        "/api/v1/organizations/current",
        headers=csrf_headers(client),
        json={"name": "Forbidden Update"},
    )

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "AUTH_FORBIDDEN"


def test_organization_update_rejects_client_organization_id(
    client: TestClient, app_schema: None
) -> None:
    register_owner(client, email="owner@unsafe-org.example.com")

    response = client.patch(
        "/api/v1/organizations/current",
        headers=csrf_headers(client),
        json={"name": "Unsafe", "organization_id": str(uuid.uuid4())},
    )

    assert response.status_code == 422


def test_staff_list_uses_opaque_pagination_and_tenant_scope(
    client: TestClient, app_schema: None
) -> None:
    _owner_id, organization_id = register_owner(
        client,
        organization_name="Page School",
        email="owner@page.example.com",
    )
    for index in range(3):
        add_staff_user(
            organization_id,
            email=f"staff-{index}@page.example.com",
            role=UserRole.OPERATOR,
        )

    other_client = TestClient(client.app)
    _other_owner, other_organization_id = register_owner(
        other_client,
        organization_name="Other School",
        email="owner@other-page.example.com",
    )
    add_staff_user(
        other_organization_id,
        email="hidden@other-page.example.com",
        role=UserRole.ADMIN,
    )

    first = client.get("/api/v1/staff", params={"limit": 2})
    assert first.status_code == 200
    first_body = first.json()
    assert len(first_body["data"]) == 2
    assert first_body["pagination"]["has_more"] is True
    cursor = first_body["pagination"]["next_cursor"]
    assert cursor and "{" not in cursor

    second = client.get("/api/v1/staff", params={"limit": 2, "cursor": cursor})
    assert second.status_code == 200
    all_rows = first_body["data"] + second.json()["data"]
    assert len(all_rows) == 4
    assert {row["organization_id"] for row in all_rows} == {str(organization_id)}
    assert all("password_hash" not in row for row in all_rows)
    assert all("refresh_tokens" not in row for row in all_rows)


def test_admin_can_view_staff_but_cross_organization_lookup_returns_404(
    client: TestClient, app_schema: None
) -> None:
    _owner_id, organization_id = register_owner(
        client,
        organization_name="Detail School",
        email="owner@detail.example.com",
        slug="detail-school",
    )
    admin_id = add_staff_user(
        organization_id,
        email="admin@detail.example.com",
        role=UserRole.ADMIN,
    )
    own_staff_id = add_staff_user(
        organization_id,
        email="operator@detail.example.com",
        role=UserRole.OPERATOR,
    )
    other_client = TestClient(client.app)
    _other_owner, other_organization_id = register_owner(
        other_client,
        organization_name="Foreign School",
        email="owner@foreign.example.com",
    )
    foreign_staff_id = add_staff_user(
        other_organization_id,
        email="foreign@foreign.example.com",
        role=UserRole.OPERATOR,
    )
    login(client, email="admin@detail.example.com", organization_slug="detail-school")

    own_response = client.get(f"/api/v1/staff/{own_staff_id}")
    foreign_response = client.get(f"/api/v1/staff/{foreign_staff_id}")

    assert own_response.status_code == 200
    assert own_response.json()["data"]["id"] == str(own_staff_id)
    assert "password_hash" not in own_response.text
    assert foreign_response.status_code == 404
    assert admin_id != foreign_staff_id


def test_staff_role_update_and_lifecycle_are_audited(client: TestClient, app_schema: None) -> None:
    _owner_id, organization_id = register_owner(
        client,
        organization_name="Lifecycle School",
        email="owner@lifecycle.example.com",
    )
    staff_id = add_staff_user(
        organization_id,
        email="staff@lifecycle.example.com",
        role=UserRole.OPERATOR,
    )
    headers = csrf_headers(client)

    updated = client.patch(
        f"/api/v1/staff/{staff_id}",
        headers=headers,
        json={"role": "viewer", "first_name": "Updated"},
    )
    deactivated = client.post(f"/api/v1/staff/{staff_id}/deactivate", headers=headers)
    reactivated = client.post(f"/api/v1/staff/{staff_id}/reactivate", headers=headers)

    assert updated.status_code == 200
    assert updated.json()["data"]["role"] == "viewer"
    assert deactivated.status_code == 200
    assert deactivated.json()["data"]["status"] == "disabled"
    assert reactivated.status_code == 200
    assert reactivated.json()["data"]["status"] == "active"

    session: Session = get_session_factory()()
    try:
        actions = set(
            session.scalars(select(AuditLog.action).where(AuditLog.entity_id == staff_id))
        )
        assert {"staff_updated", "staff_deactivated", "staff_reactivated"} <= actions
    finally:
        session.close()


def test_final_administrator_cannot_be_demoted(client: TestClient, app_schema: None) -> None:
    owner_id, _organization_id = register_owner(
        client,
        organization_name="Final Admin School",
        email="owner@final-admin.example.com",
    )

    response = client.patch(
        f"/api/v1/staff/{owner_id}",
        headers=csrf_headers(client),
        json={"role": "operator"},
    )

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "FINAL_ADMINISTRATOR_REQUIRED"


def test_self_deactivation_is_rejected(client: TestClient, app_schema: None) -> None:
    owner_id, _organization_id = register_owner(
        client,
        organization_name="Self Guard School",
        email="owner@self-guard.example.com",
    )

    response = client.post(
        f"/api/v1/staff/{owner_id}/deactivate",
        headers=csrf_headers(client),
    )

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "SELF_DEACTIVATION_NOT_ALLOWED"


def test_invalid_staff_role_and_client_organization_id_are_rejected(
    client: TestClient, app_schema: None
) -> None:
    _owner_id, organization_id = register_owner(
        client,
        organization_name="Validation School",
        email="owner@validation.example.com",
    )
    staff_id = add_staff_user(
        organization_id,
        email="staff@validation.example.com",
        role=UserRole.OPERATOR,
    )

    invalid_role = client.patch(
        f"/api/v1/staff/{staff_id}",
        headers=csrf_headers(client),
        json={"role": "owner"},
    )
    unsafe_tenant = client.patch(
        f"/api/v1/staff/{staff_id}",
        headers=csrf_headers(client),
        json={"first_name": "Unsafe", "organization_id": str(uuid.uuid4())},
    )

    assert invalid_role.status_code == 422
    assert unsafe_tenant.status_code == 422


@pytest.mark.parametrize("role", [UserRole.OPERATOR, UserRole.VIEWER])
def test_operator_and_viewer_cannot_list_or_manage_staff(
    client: TestClient, app_schema: None, role: UserRole
) -> None:
    _owner_id, organization_id = register_owner(
        client,
        organization_name="Staff RBAC School",
        email="owner@staff-rbac.example.com",
        slug="staff-rbac-school",
    )
    email = f"{role.value}@staff-rbac.example.com"
    user_id = add_staff_user(organization_id, email=email, role=role)
    login(client, email=email, organization_slug="staff-rbac-school")

    list_response = client.get("/api/v1/staff")
    update_response = client.patch(
        f"/api/v1/staff/{user_id}",
        headers=csrf_headers(client),
        json={"first_name": "Forbidden"},
    )

    assert list_response.status_code == 403
    assert update_response.status_code == 403


def test_unauthenticated_staff_request_returns_401(client: TestClient, app_schema: None) -> None:
    response = client.get("/api/v1/staff")

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "AUTH_INVALID"


def test_deactivated_staff_cannot_authenticate(client: TestClient, app_schema: None) -> None:
    _owner_id, organization_id = register_owner(
        client,
        organization_name="Disabled School",
        email="owner@disabled.example.com",
    )
    add_staff_user(
        organization_id,
        email="disabled@disabled.example.com",
        role=UserRole.OPERATOR,
        status=UserStatus.DISABLED,
    )
    client.cookies.clear()

    response = client.post(
        "/api/v1/auth/login",
        json={"email": "disabled@disabled.example.com", "password": "Password1"},
    )

    assert response.status_code == 403


def test_deactivation_revokes_sessions_across_reactivation(
    client: TestClient, app_schema: None
) -> None:
    _owner_id, organization_id = register_owner(
        client,
        organization_name="Session Guard School",
        email="owner@session-guard.example.com",
        slug="session-guard-school",
    )
    staff_id = add_staff_user(
        organization_id,
        email="operator@session-guard.example.com",
        role=UserRole.OPERATOR,
    )
    operator_client = TestClient(client.app)
    login(
        operator_client,
        email="operator@session-guard.example.com",
        organization_slug="session-guard-school",
    )
    assert operator_client.get("/api/v1/organizations/current").status_code == 200

    headers = csrf_headers(client)
    deactivated = client.post(f"/api/v1/staff/{staff_id}/deactivate", headers=headers)
    reactivated = client.post(f"/api/v1/staff/{staff_id}/reactivate", headers=headers)

    assert deactivated.status_code == 200
    assert reactivated.status_code == 200
    assert operator_client.get("/api/v1/organizations/current").status_code == 401

    session: Session = get_session_factory()()
    try:
        user = session.get(User, staff_id)
        assert user is not None and user.session_version == 1
        active_tokens = list(
            session.scalars(
                select(RefreshToken).where(
                    RefreshToken.user_id == staff_id,
                    RefreshToken.revoked_at.is_(None),
                )
            )
        )
        assert active_tokens == []
    finally:
        session.close()
