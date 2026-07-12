from __future__ import annotations

import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.orm import Session

from app.api.dependencies.auth import AuthContext, require_csrf, require_roles
from app.api.pagination import decode_cursor
from app.api.request import client_ip
from app.api.responses import paginated_response, success_response
from app.api.schemas.common import PaginatedEnvelope, SuccessEnvelope
from app.api.schemas.staff import (
    InvitationCreateRequest,
    InvitationResponse,
    StaffResponse,
    StaffUpdateRequest,
)
from app.core.config import Settings, get_settings
from app.db.enums import UserRole
from app.db.session import get_db_session
from app.services.invitations import InvitationService
from app.services.staff import StaffService

API_V1_PREFIX = get_settings().api_v1_prefix
router = APIRouter(prefix=f"{API_V1_PREFIX}/staff", tags=["staff"])
ADMIN_DEPENDENCY = require_roles(UserRole.OWNER, UserRole.ADMIN)


def get_staff_service(
    session: Annotated[Session, Depends(get_db_session)],
) -> StaffService:
    return StaffService(session=session)


def get_invitation_service(
    session: Annotated[Session, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> InvitationService:
    return InvitationService(session=session, settings=settings)


@router.get("", response_model=PaginatedEnvelope[StaffResponse])
def list_staff(
    auth: Annotated[AuthContext, Depends(ADMIN_DEPENDENCY)],
    service: Annotated[StaffService, Depends(get_staff_service)],
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    cursor: str | None = None,
) -> dict[str, Any]:
    decoded_cursor = decode_cursor(cursor) if cursor is not None else None
    page = service.list_staff(
        organization_id=auth.organization_id,
        limit=limit,
        cursor=decoded_cursor,
    )
    data = [StaffResponse.model_validate(user).model_dump(mode="json") for user in page.items]
    return paginated_response(
        data,
        limit=limit,
        next_cursor=page.next_cursor,
        has_more=page.has_more,
    )


@router.post(
    "/invitations",
    status_code=status.HTTP_201_CREATED,
    response_model=SuccessEnvelope[InvitationResponse],
    response_model_exclude_none=True,
)
def create_invitation(
    payload: InvitationCreateRequest,
    request: Request,
    auth: Annotated[AuthContext, Depends(ADMIN_DEPENDENCY)],
    _csrf: Annotated[None, Depends(require_csrf)],
    service: Annotated[InvitationService, Depends(get_invitation_service)],
) -> dict[str, Any]:
    created = service.create_invitation(
        organization_id=auth.organization_id,
        actor_user_id=auth.user.id,
        payload=payload,
        ip_address=client_ip(request),
    )
    response = service.invitation_response(
        created.invitation,
        invitation_url=created.invitation_url,
    )
    return success_response(response.model_dump(mode="json", exclude_none=True))


@router.get(
    "/invitations",
    response_model=PaginatedEnvelope[InvitationResponse],
    response_model_exclude_none=True,
)
def list_invitations(
    auth: Annotated[AuthContext, Depends(ADMIN_DEPENDENCY)],
    service: Annotated[InvitationService, Depends(get_invitation_service)],
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    cursor: str | None = None,
) -> dict[str, Any]:
    decoded_cursor = decode_cursor(cursor) if cursor is not None else None
    page = service.list_invitations(
        organization_id=auth.organization_id,
        limit=limit,
        cursor=decoded_cursor,
    )
    data = [
        service.invitation_response(invitation).model_dump(mode="json", exclude_none=True)
        for invitation in page.items
    ]
    return paginated_response(
        data,
        limit=limit,
        next_cursor=page.next_cursor,
        has_more=page.has_more,
    )


@router.post(
    "/invitations/{invitation_id}/revoke",
    response_model=SuccessEnvelope[InvitationResponse],
    response_model_exclude_none=True,
)
def revoke_invitation(
    invitation_id: uuid.UUID,
    request: Request,
    auth: Annotated[AuthContext, Depends(ADMIN_DEPENDENCY)],
    _csrf: Annotated[None, Depends(require_csrf)],
    service: Annotated[InvitationService, Depends(get_invitation_service)],
) -> dict[str, Any]:
    invitation = service.revoke_invitation(
        organization_id=auth.organization_id,
        actor_user_id=auth.user.id,
        invitation_id=invitation_id,
        ip_address=client_ip(request),
    )
    response = service.invitation_response(invitation)
    return success_response(response.model_dump(mode="json", exclude_none=True))


@router.get("/{user_id}", response_model=SuccessEnvelope[StaffResponse])
def get_staff_member(
    user_id: uuid.UUID,
    auth: Annotated[AuthContext, Depends(ADMIN_DEPENDENCY)],
    service: Annotated[StaffService, Depends(get_staff_service)],
) -> dict[str, Any]:
    user = service.get_staff(organization_id=auth.organization_id, user_id=user_id)
    response = StaffResponse.model_validate(user)
    return success_response(response.model_dump(mode="json"))


@router.patch("/{user_id}", response_model=SuccessEnvelope[StaffResponse])
def update_staff_member(
    user_id: uuid.UUID,
    payload: StaffUpdateRequest,
    request: Request,
    auth: Annotated[AuthContext, Depends(ADMIN_DEPENDENCY)],
    _csrf: Annotated[None, Depends(require_csrf)],
    service: Annotated[StaffService, Depends(get_staff_service)],
) -> dict[str, Any]:
    user = service.update_staff(
        organization_id=auth.organization_id,
        actor_user_id=auth.user.id,
        user_id=user_id,
        payload=payload,
        ip_address=client_ip(request),
    )
    response = StaffResponse.model_validate(user)
    return success_response(response.model_dump(mode="json"))


@router.post("/{user_id}/deactivate", response_model=SuccessEnvelope[StaffResponse])
def deactivate_staff_member(
    user_id: uuid.UUID,
    request: Request,
    auth: Annotated[AuthContext, Depends(ADMIN_DEPENDENCY)],
    _csrf: Annotated[None, Depends(require_csrf)],
    service: Annotated[StaffService, Depends(get_staff_service)],
) -> dict[str, Any]:
    user = service.deactivate_staff(
        organization_id=auth.organization_id,
        actor_user_id=auth.user.id,
        user_id=user_id,
        ip_address=client_ip(request),
    )
    response = StaffResponse.model_validate(user)
    return success_response(response.model_dump(mode="json"))


@router.post("/{user_id}/reactivate", response_model=SuccessEnvelope[StaffResponse])
def reactivate_staff_member(
    user_id: uuid.UUID,
    request: Request,
    auth: Annotated[AuthContext, Depends(ADMIN_DEPENDENCY)],
    _csrf: Annotated[None, Depends(require_csrf)],
    service: Annotated[StaffService, Depends(get_staff_service)],
) -> dict[str, Any]:
    user = service.reactivate_staff(
        organization_id=auth.organization_id,
        actor_user_id=auth.user.id,
        user_id=user_id,
        ip_address=client_ip(request),
    )
    response = StaffResponse.model_validate(user)
    return success_response(response.model_dump(mode="json"))
