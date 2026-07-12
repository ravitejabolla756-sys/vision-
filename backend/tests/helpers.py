from __future__ import annotations

import uuid

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import hash_secret
from app.db.enums import UserRole, UserStatus
from app.db.models import User
from app.db.session import get_session_factory


def register_owner(
    client: TestClient,
    *,
    organization_name: str = "Pilot School",
    email: str = "owner@pilot.example.com",
    slug: str | None = None,
) -> tuple[uuid.UUID, uuid.UUID]:
    payload: dict[str, object] = {
        "organization_name": organization_name,
        "email": email,
        "password": "Password1",
        "first_name": "Pilot",
        "last_name": "Owner",
    }
    if slug is not None:
        payload["organization_slug"] = slug
    response = client.post("/api/v1/auth/register", json=payload)
    assert response.status_code == 201
    user = response.json()["data"]["user"]
    return uuid.UUID(user["id"]), uuid.UUID(user["organization_id"])


def csrf_headers(client: TestClient) -> dict[str, str]:
    settings = get_settings()
    token = client.cookies.get(settings.csrf_cookie_name)
    assert token is not None
    return {settings.csrf_header_name: token}


def add_staff_user(
    organization_id: uuid.UUID,
    *,
    email: str,
    role: UserRole,
    status: UserStatus = UserStatus.ACTIVE,
    password: str = "Password1",
    first_name: str = "Staff",
    last_name: str = "Member",
) -> uuid.UUID:
    session: Session = get_session_factory()()
    try:
        user = User(
            organization_id=organization_id,
            email=email,
            password_hash=hash_secret(password),
            first_name=first_name,
            last_name=last_name,
            role=role,
            status=status,
        )
        session.add(user)
        session.commit()
        return user.id
    finally:
        session.close()


def login(
    client: TestClient,
    *,
    email: str,
    organization_slug: str | None = None,
    password: str = "Password1",
) -> None:
    client.cookies.clear()
    payload: dict[str, object] = {"email": email, "password": password}
    if organization_slug is not None:
        payload["organization_slug"] = organization_slug
    response = client.post("/api/v1/auth/login", json=payload)
    assert response.status_code == 200
