from __future__ import annotations

from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import hash_secret, verify_secret
from app.db import Base
from app.db.enums import UserRole, UserStatus
from app.db.models import RefreshToken, User
from app.db.session import get_engine, get_session_factory
from tests.factories import make_organization, make_user


@pytest.fixture
def app_schema() -> Generator[None, None, None]:
    engine = get_engine()
    Base.metadata.create_all(engine)
    try:
        yield
    finally:
        Base.metadata.drop_all(engine)
        engine.dispose()


def test_register_sets_session_cookies_and_hashes_password(
    client: TestClient, app_schema: None
) -> None:
    response = client.post(
        "/api/v1/auth/register",
        json={
            "organization_name": "Pilot School",
            "email": "owner@pilot.example.com",
            "password": "Password1",
            "first_name": "Pilot",
            "last_name": "Owner",
        },
    )

    assert response.status_code == 201
    body = response.json()
    assert body["data"]["user"]["role"] == "owner"
    assert body["data"]["user"]["organization"]["slug"] == "pilot-school"

    settings = get_settings()
    assert client.cookies.get(settings.access_cookie_name)
    assert client.cookies.get(settings.refresh_cookie_name)
    assert client.cookies.get(settings.csrf_cookie_name) == body["data"]["csrf_token"]

    session: Session = get_session_factory()()
    try:
        user = session.scalar(select(User).where(User.email == "owner@pilot.example.com"))
        assert user is not None
        assert user.password_hash != "Password1"
        assert verify_secret("Password1", user.password_hash)
    finally:
        session.close()


def test_login_and_me_round_trip(client: TestClient, app_schema: None) -> None:
    client.post(
        "/api/v1/auth/register",
        json={
            "organization_name": "Round Trip School",
            "email": "owner@roundtrip.example.com",
            "password": "Password1",
            "first_name": "Round",
            "last_name": "Trip",
        },
    )
    client.cookies.clear()

    login_response = client.post(
        "/api/v1/auth/login",
        json={"email": "owner@roundtrip.example.com", "password": "Password1"},
    )

    assert login_response.status_code == 200
    me_response = client.get("/api/v1/auth/me")
    assert me_response.status_code == 200
    assert me_response.json()["data"]["user"]["email"] == "owner@roundtrip.example.com"


def test_registration_normalizes_email(client: TestClient, app_schema: None) -> None:
    response = client.post(
        "/api/v1/auth/register",
        json={
            "organization_name": "Normalized School",
            "email": "Owner@Normalized.Example.com",
            "password": "Password1",
            "first_name": "Normalized",
            "last_name": "Owner",
        },
    )

    assert response.status_code == 201
    assert response.json()["data"]["user"]["email"] == "owner@normalized.example.com"


def test_login_requires_organization_context_for_duplicate_email(
    client: TestClient, app_schema: None
) -> None:
    session: Session = get_session_factory()()
    try:
        org_a = make_organization(slug="alpha")
        org_b = make_organization(slug="bravo")
        session.add_all([org_a, org_b])
        session.flush()
        session.add_all(
            [
                make_user(
                    org_a.id,
                    email="shared@school.example.com",
                    password_hash=hash_secret("Password1"),
                    role=UserRole.ADMIN,
                    status=UserStatus.ACTIVE,
                ),
                make_user(
                    org_b.id,
                    email="shared@school.example.com",
                    password_hash=hash_secret("Password1"),
                    role=UserRole.ADMIN,
                    status=UserStatus.ACTIVE,
                ),
            ]
        )
        session.commit()
    finally:
        session.close()

    response = client.post(
        "/api/v1/auth/login",
        json={"email": "shared@school.example.com", "password": "Password1"},
    )

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "ORGANIZATION_CONTEXT_REQUIRED"


def test_refresh_rotates_refresh_token(client: TestClient, app_schema: None) -> None:
    client.post(
        "/api/v1/auth/register",
        json={
            "organization_name": "Refresh School",
            "email": "owner@refresh.example.com",
            "password": "Password1",
            "first_name": "Refresh",
            "last_name": "Owner",
        },
    )
    settings = get_settings()
    previous_refresh_token = client.cookies.get(settings.refresh_cookie_name)
    csrf_token = client.cookies.get(settings.csrf_cookie_name)

    response = client.post(
        "/api/v1/auth/refresh",
        headers={settings.csrf_header_name: csrf_token or ""},
    )

    assert response.status_code == 200
    current_refresh_token = client.cookies.get(settings.refresh_cookie_name)
    assert current_refresh_token
    assert current_refresh_token != previous_refresh_token

    session: Session = get_session_factory()()
    try:
        refresh_tokens = list(session.scalars(select(RefreshToken)))
        assert len(refresh_tokens) == 2
        assert sum(token.revoked_at is not None for token in refresh_tokens) == 1
    finally:
        session.close()


def test_logout_requires_csrf_and_revokes_refresh_token(
    client: TestClient, app_schema: None
) -> None:
    client.post(
        "/api/v1/auth/register",
        json={
            "organization_name": "Logout School",
            "email": "owner@logout.example.com",
            "password": "Password1",
            "first_name": "Logout",
            "last_name": "Owner",
        },
    )
    settings = get_settings()

    forbidden_response = client.post("/api/v1/auth/logout")
    assert forbidden_response.status_code == 403
    assert forbidden_response.json()["error"]["code"] == "CSRF_TOKEN_INVALID"

    logout_response = client.post(
        "/api/v1/auth/logout",
        headers={settings.csrf_header_name: client.cookies.get(settings.csrf_cookie_name) or ""},
    )
    assert logout_response.status_code == 200
    assert logout_response.json()["data"]["logged_out"] is True

    session: Session = get_session_factory()()
    try:
        refresh_token = session.scalar(select(RefreshToken))
        assert refresh_token is not None
        assert refresh_token.revoked_at is not None
    finally:
        session.close()
