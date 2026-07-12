from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request, Response, status
from sqlalchemy.orm import Session

from app.api.request import client_ip
from app.api.responses import success_response
from app.api.schemas.common import SuccessEnvelope
from app.api.schemas.staff import (
    InvitationAcceptanceResponse,
    InvitationAcceptRequest,
    StaffResponse,
)
from app.core.config import Settings, get_settings
from app.db.session import get_db_session
from app.services.invitations import InvitationService

API_V1_PREFIX = get_settings().api_v1_prefix
router = APIRouter(prefix=f"{API_V1_PREFIX}/auth/invitations", tags=["authentication"])


def get_invitation_service(
    session: Annotated[Session, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> InvitationService:
    return InvitationService(session=session, settings=settings)


@router.post(
    "/accept",
    status_code=status.HTTP_201_CREATED,
    response_model=SuccessEnvelope[InvitationAcceptanceResponse],
)
def accept_invitation(
    payload: InvitationAcceptRequest,
    request: Request,
    response: Response,
    service: Annotated[InvitationService, Depends(get_invitation_service)],
) -> dict[str, Any]:
    accepted = service.accept_invitation(payload=payload, ip_address=client_ip(request))
    if not accepted.created:
        response.status_code = status.HTTP_200_OK
    staff = StaffResponse.model_validate(accepted.user)
    result = InvitationAcceptanceResponse(staff=staff)
    return success_response(result.model_dump(mode="json"))
