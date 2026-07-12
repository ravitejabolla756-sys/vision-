from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.api.dependencies.auth import AuthContext, get_current_auth, require_csrf, require_roles
from app.api.request import client_ip
from app.api.responses import success_response
from app.api.schemas.common import SuccessEnvelope
from app.api.schemas.organization import OrganizationResponse, OrganizationUpdateRequest
from app.core.config import get_settings
from app.db.enums import UserRole
from app.db.session import get_db_session
from app.services.organization import OrganizationService

API_V1_PREFIX = get_settings().api_v1_prefix
router = APIRouter(prefix=f"{API_V1_PREFIX}/organizations", tags=["organizations"])


def get_organization_service(
    session: Annotated[Session, Depends(get_db_session)],
) -> OrganizationService:
    return OrganizationService(session=session)


@router.get("/current", response_model=SuccessEnvelope[OrganizationResponse])
def get_current_organization(
    auth: Annotated[AuthContext, Depends(get_current_auth)],
    service: Annotated[OrganizationService, Depends(get_organization_service)],
) -> dict[str, Any]:
    organization = service.get_current(auth.organization_id)
    response = OrganizationResponse.model_validate(organization)
    return success_response(response.model_dump(mode="json"))


@router.patch("/current", response_model=SuccessEnvelope[OrganizationResponse])
def update_current_organization(
    payload: OrganizationUpdateRequest,
    request: Request,
    auth: Annotated[
        AuthContext,
        Depends(require_roles(UserRole.OWNER, UserRole.ADMIN)),
    ],
    _csrf: Annotated[None, Depends(require_csrf)],
    service: Annotated[OrganizationService, Depends(get_organization_service)],
) -> dict[str, Any]:
    organization = service.update_current(
        organization_id=auth.organization_id,
        actor_user_id=auth.user.id,
        payload=payload,
        ip_address=client_ip(request),
    )
    response = OrganizationResponse.model_validate(organization)
    return success_response(response.model_dump(mode="json"))
