from __future__ import annotations

import uuid
from collections.abc import Callable
from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, Request, status
from sqlalchemy.orm import Session

from app.api.errors import ApiError
from app.core.config import Settings, get_settings
from app.db.enums import UserRole
from app.db.models import User
from app.db.session import get_db_session
from app.services.auth import AuthService


@dataclass(slots=True)
class AuthContext:
    user: User
    organization_id: uuid.UUID
    role: UserRole


def get_auth_service(
    session: Annotated[Session, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> AuthService:
    return AuthService(session=session, settings=settings)


def get_current_auth(
    request: Request,
    auth_service: Annotated[AuthService, Depends(get_auth_service)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> AuthContext:
    access_token = request.cookies.get(settings.access_cookie_name)
    if access_token is None:
        raise ApiError(
            status_code=status.HTTP_401_UNAUTHORIZED,
            code="AUTH_INVALID",
            message="Authentication is required.",
        )

    authenticated = auth_service.get_authenticated_user(access_token)
    return AuthContext(
        user=authenticated.user,
        organization_id=authenticated.organization.id,
        role=authenticated.user.role,
    )


def get_current_user(auth: Annotated[AuthContext, Depends(get_current_auth)]) -> User:
    return auth.user


def get_optional_auth(
    request: Request,
    auth_service: Annotated[AuthService, Depends(get_auth_service)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> AuthContext | None:
    access_token = request.cookies.get(settings.access_cookie_name)
    if access_token is None:
        return None
    try:
        authenticated = auth_service.get_authenticated_user(access_token)
    except ApiError:
        return None
    return AuthContext(
        user=authenticated.user,
        organization_id=authenticated.organization.id,
        role=authenticated.user.role,
    )


def require_roles(*roles: UserRole) -> Callable[[AuthContext], AuthContext]:
    allowed = set(roles)

    def dependency(auth: Annotated[AuthContext, Depends(get_current_auth)]) -> AuthContext:
        if auth.role not in allowed:
            raise ApiError(
                status_code=status.HTTP_403_FORBIDDEN,
                code="AUTH_FORBIDDEN",
                message="You do not have permission to perform this action.",
            )
        return auth

    return dependency


def require_csrf(
    request: Request,
    settings: Annotated[Settings, Depends(get_settings)],
) -> None:
    cookie_token = request.cookies.get(settings.csrf_cookie_name)
    header_token = request.headers.get(settings.csrf_header_name)
    if cookie_token is None or header_token is None or cookie_token != header_token:
        raise ApiError(
            status_code=status.HTTP_403_FORBIDDEN,
            code="CSRF_TOKEN_INVALID",
            message="The security token is missing or invalid.",
        )
