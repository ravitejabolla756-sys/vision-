from __future__ import annotations

import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.orm import Session

from app.api.dependencies.auth import AuthContext, get_current_auth, require_csrf, require_roles
from app.api.pagination import decode_cursor
from app.api.request import client_ip
from app.api.responses import paginated_response, success_response
from app.api.schemas.common import PaginatedEnvelope, SuccessEnvelope
from app.api.schemas.edge import (
    EdgeCredentialRotationResponse,
    EdgeDeviceResponse,
    EdgeDeviceUpdateRequest,
    PairingCodeCreatedResponse,
    PairingCodeResponse,
)
from app.core.config import Settings, get_settings
from app.db.enums import UserRole
from app.db.session import get_db_session
from app.services.edge_devices import EdgeDeviceService

API_V1_PREFIX = get_settings().api_v1_prefix
router = APIRouter(prefix=f"{API_V1_PREFIX}/edge-devices", tags=["edge-devices"])
ADMIN_DEPENDENCY = require_roles(UserRole.OWNER, UserRole.ADMIN)


def get_edge_device_service(
    session: Annotated[Session, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> EdgeDeviceService:
    return EdgeDeviceService(session=session, settings=settings)


@router.post(
    "/pairing-codes",
    status_code=status.HTTP_201_CREATED,
    response_model=SuccessEnvelope[PairingCodeCreatedResponse],
)
def create_pairing_code(
    request: Request,
    auth: Annotated[AuthContext, Depends(ADMIN_DEPENDENCY)],
    _csrf: Annotated[None, Depends(require_csrf)],
    service: Annotated[EdgeDeviceService, Depends(get_edge_device_service)],
) -> dict[str, Any]:
    created = service.create_pairing_code(
        organization_id=auth.organization_id,
        actor_user_id=auth.user.id,
        ip_address=client_ip(request),
    )
    response = service.pairing_code_response(created.pairing_code)
    payload = PairingCodeCreatedResponse(**response.model_dump(), code=created.raw_code)
    return success_response(payload.model_dump(mode="json"))


@router.get(
    "/pairing-codes",
    response_model=PaginatedEnvelope[PairingCodeResponse],
)
def list_pairing_codes(
    auth: Annotated[AuthContext, Depends(ADMIN_DEPENDENCY)],
    service: Annotated[EdgeDeviceService, Depends(get_edge_device_service)],
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    cursor: str | None = None,
) -> dict[str, Any]:
    page = service.list_pairing_codes(
        organization_id=auth.organization_id,
        limit=limit,
        cursor=decode_cursor(cursor) if cursor is not None else None,
    )
    data = [service.pairing_code_response(item).model_dump(mode="json") for item in page.items]
    return paginated_response(
        data,
        limit=limit,
        next_cursor=page.next_cursor,
        has_more=page.has_more,
    )


@router.post(
    "/pairing-codes/{pairing_code_id}/revoke",
    response_model=SuccessEnvelope[PairingCodeResponse],
)
def revoke_pairing_code(
    pairing_code_id: uuid.UUID,
    request: Request,
    auth: Annotated[AuthContext, Depends(ADMIN_DEPENDENCY)],
    _csrf: Annotated[None, Depends(require_csrf)],
    service: Annotated[EdgeDeviceService, Depends(get_edge_device_service)],
) -> dict[str, Any]:
    pairing_code = service.revoke_pairing_code(
        organization_id=auth.organization_id,
        actor_user_id=auth.user.id,
        pairing_code_id=pairing_code_id,
        ip_address=client_ip(request),
    )
    response = service.pairing_code_response(pairing_code)
    return success_response(response.model_dump(mode="json"))


@router.get("", response_model=PaginatedEnvelope[EdgeDeviceResponse])
def list_edge_devices(
    auth: Annotated[AuthContext, Depends(get_current_auth)],
    service: Annotated[EdgeDeviceService, Depends(get_edge_device_service)],
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    cursor: str | None = None,
) -> dict[str, Any]:
    page = service.list_devices(
        organization_id=auth.organization_id,
        limit=limit,
        cursor=decode_cursor(cursor) if cursor is not None else None,
    )
    data = [service.device_response(item).model_dump(mode="json") for item in page.items]
    return paginated_response(
        data,
        limit=limit,
        next_cursor=page.next_cursor,
        has_more=page.has_more,
    )


@router.get("/{device_id}", response_model=SuccessEnvelope[EdgeDeviceResponse])
def get_edge_device(
    device_id: uuid.UUID,
    auth: Annotated[AuthContext, Depends(get_current_auth)],
    service: Annotated[EdgeDeviceService, Depends(get_edge_device_service)],
) -> dict[str, Any]:
    device = service.get_device(organization_id=auth.organization_id, device_id=device_id)
    return success_response(service.device_response(device).model_dump(mode="json"))


@router.patch("/{device_id}", response_model=SuccessEnvelope[EdgeDeviceResponse])
def update_edge_device(
    device_id: uuid.UUID,
    payload: EdgeDeviceUpdateRequest,
    request: Request,
    auth: Annotated[AuthContext, Depends(ADMIN_DEPENDENCY)],
    _csrf: Annotated[None, Depends(require_csrf)],
    service: Annotated[EdgeDeviceService, Depends(get_edge_device_service)],
) -> dict[str, Any]:
    device = service.update_device(
        organization_id=auth.organization_id,
        actor_user_id=auth.user.id,
        device_id=device_id,
        display_name=payload.display_name,
        ip_address=client_ip(request),
    )
    return success_response(service.device_response(device).model_dump(mode="json"))


@router.post("/{device_id}/revoke", response_model=SuccessEnvelope[EdgeDeviceResponse])
def revoke_edge_device(
    device_id: uuid.UUID,
    request: Request,
    auth: Annotated[AuthContext, Depends(ADMIN_DEPENDENCY)],
    _csrf: Annotated[None, Depends(require_csrf)],
    service: Annotated[EdgeDeviceService, Depends(get_edge_device_service)],
) -> dict[str, Any]:
    device = service.revoke_device(
        organization_id=auth.organization_id,
        actor_user_id=auth.user.id,
        device_id=device_id,
        ip_address=client_ip(request),
    )
    return success_response(service.device_response(device).model_dump(mode="json"))


@router.post(
    "/{device_id}/rotate-credential",
    response_model=SuccessEnvelope[EdgeCredentialRotationResponse],
)
def rotate_edge_device_credential(
    device_id: uuid.UUID,
    request: Request,
    auth: Annotated[AuthContext, Depends(ADMIN_DEPENDENCY)],
    _csrf: Annotated[None, Depends(require_csrf)],
    service: Annotated[EdgeDeviceService, Depends(get_edge_device_service)],
) -> dict[str, Any]:
    issued = service.rotate_credential(
        organization_id=auth.organization_id,
        actor_user_id=auth.user.id,
        device_id=device_id,
        ip_address=client_ip(request),
    )
    response = EdgeCredentialRotationResponse(
        device_id=issued.device.id,
        credential=issued.raw_credential,
        credential_version=issued.device.credential_version,
    )
    return success_response(response.model_dump(mode="json"))
