from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response, status

from app.api.dependencies.auth import (
    AuthContext,
    get_auth_service,
    get_current_auth,
    get_optional_auth,
    require_csrf,
)
from app.api.errors import ApiError
from app.api.responses import success_response
from app.api.schemas.auth import LoginRequest, RegisterRequest
from app.core.config import Settings, get_settings
from app.services.auth import AuthService

API_V1_PREFIX = get_settings().api_v1_prefix
router = APIRouter(prefix=f"{API_V1_PREFIX}/auth")


def _client_ip(request: Request) -> str | None:
    client = request.client
    return client.host if client is not None else None


def _user_agent(request: Request) -> str | None:
    user_agent = request.headers.get("user-agent")
    return user_agent[:512] if user_agent else None


@router.post("/register", status_code=status.HTTP_201_CREATED)
def register(
    payload: RegisterRequest,
    request: Request,
    response: Response,
    auth_service: Annotated[AuthService, Depends(get_auth_service)],
) -> dict[str, object]:
    session_result = auth_service.register_owner(
        payload,
        ip_address=_client_ip(request),
        user_agent=_user_agent(request),
    )
    auth_service.apply_session_cookies(response, session_result)
    return success_response(session_result.payload.model_dump())


@router.post("/login")
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    auth_service: Annotated[AuthService, Depends(get_auth_service)],
) -> dict[str, object]:
    session_result = auth_service.login(
        payload,
        ip_address=_client_ip(request),
        user_agent=_user_agent(request),
    )
    auth_service.apply_session_cookies(response, session_result)
    return success_response(session_result.payload.model_dump())


@router.get("/me")
def me(auth: Annotated[AuthContext, Depends(get_current_auth)]) -> dict[str, object]:
    return success_response(
        {
            "user": {
                "id": str(auth.user.id),
                "organization_id": str(auth.user.organization_id),
                "email": auth.user.email,
                "first_name": auth.user.first_name,
                "last_name": auth.user.last_name,
                "role": auth.user.role.value,
                "status": auth.user.status.value,
                "organization": {
                    "id": str(auth.user.organization.id),
                    "name": auth.user.organization.name,
                    "slug": auth.user.organization.slug,
                },
            }
        }
    )


@router.post("/refresh")
def refresh(
    request: Request,
    response: Response,
    _csrf: Annotated[None, Depends(require_csrf)],
    auth_service: Annotated[AuthService, Depends(get_auth_service)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> dict[str, object]:
    refresh_token = request.cookies.get(settings.refresh_cookie_name)
    if refresh_token is None:
        raise ApiError(
            status_code=status.HTTP_401_UNAUTHORIZED,
            code="SESSION_EXPIRED",
            message="Your session has expired.",
        )
    session_result = auth_service.refresh(
        refresh_token,
        ip_address=_client_ip(request),
        user_agent=_user_agent(request),
    )
    auth_service.apply_session_cookies(response, session_result)
    return success_response(session_result.payload.model_dump())


@router.post("/logout")
def logout(
    request: Request,
    response: Response,
    _csrf: Annotated[None, Depends(require_csrf)],
    auth_service: Annotated[AuthService, Depends(get_auth_service)],
    settings: Annotated[Settings, Depends(get_settings)],
    auth: Annotated[AuthContext | None, Depends(get_optional_auth)],
) -> dict[str, object]:
    refresh_token = request.cookies.get(settings.refresh_cookie_name)
    auth_service.logout(
        refresh_token,
        current_user=auth.user if auth is not None else None,
        ip_address=_client_ip(request),
    )
    auth_service.clear_session_cookies(response)
    return success_response({"logged_out": True})
