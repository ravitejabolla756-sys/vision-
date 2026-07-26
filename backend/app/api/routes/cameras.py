from __future__ import annotations

import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.orm import Session

from app.api.dependencies.auth import AuthContext, get_current_auth, require_csrf, require_roles
from app.api.pagination import decode_cursor
from app.api.request import client_ip
from app.api.responses import paginated_response, success_response
from app.api.schemas.camera import (
    CameraCountingConfigRequest,
    CameraCountingConfigResponse,
    CameraCreateRequest,
    CameraHealthHistoryResponse,
    CameraResponse,
    CameraUpdateRequest,
    ZoneCreateRequest,
    ZoneResponse,
    ZoneUpdateRequest,
)
from app.api.schemas.common import PaginatedEnvelope, SuccessEnvelope
from app.core.config import Settings, get_settings
from app.db.enums import CameraStatus, UserRole
from app.db.session import get_db_session
from app.services.cameras import CameraService

API_V1_PREFIX = get_settings().api_v1_prefix
router = APIRouter(prefix=f"{API_V1_PREFIX}/cameras", tags=["cameras"])
ADMIN_DEPENDENCY = require_roles(UserRole.OWNER, UserRole.ADMIN)


def get_camera_service(
    session: Annotated[Session, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> CameraService:
    return CameraService(session=session, settings=settings)


@router.post(
    "", status_code=status.HTTP_201_CREATED, response_model=SuccessEnvelope[CameraResponse]
)
def create_camera(
    payload: CameraCreateRequest,
    request: Request,
    auth: Annotated[AuthContext, Depends(ADMIN_DEPENDENCY)],
    _csrf: Annotated[None, Depends(require_csrf)],
    service: Annotated[CameraService, Depends(get_camera_service)],
) -> dict[str, Any]:
    camera = service.create_camera(
        organization_id=auth.organization_id,
        actor_user_id=auth.user.id,
        payload=payload,
        ip_address=client_ip(request),
    )
    return success_response(service.camera_response(camera).model_dump(mode="json"))


@router.get("", response_model=PaginatedEnvelope[CameraResponse])
def list_cameras(
    auth: Annotated[AuthContext, Depends(get_current_auth)],
    service: Annotated[CameraService, Depends(get_camera_service)],
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    cursor: str | None = None,
    search: Annotated[str | None, Query(max_length=100)] = None,
    edge_device_id: uuid.UUID | None = None,
    health_status: CameraStatus | None = None,
    enabled: bool | None = None,
) -> dict[str, Any]:
    page = service.list_cameras(
        organization_id=auth.organization_id,
        limit=limit,
        cursor=decode_cursor(cursor) if cursor is not None else None,
        search=search,
        edge_device_id=edge_device_id,
        health_status=health_status,
        enabled=enabled,
    )
    data = [service.camera_response(camera).model_dump(mode="json") for camera in page.items]
    return paginated_response(
        data, limit=limit, next_cursor=page.next_cursor, has_more=page.has_more
    )


@router.get("/{camera_id}", response_model=SuccessEnvelope[CameraResponse])
def get_camera(
    camera_id: uuid.UUID,
    auth: Annotated[AuthContext, Depends(get_current_auth)],
    service: Annotated[CameraService, Depends(get_camera_service)],
) -> dict[str, Any]:
    camera = service.get_camera(organization_id=auth.organization_id, camera_id=camera_id)
    return success_response(service.camera_response(camera).model_dump(mode="json"))


@router.patch("/{camera_id}", response_model=SuccessEnvelope[CameraResponse])
def update_camera(
    camera_id: uuid.UUID,
    payload: CameraUpdateRequest,
    request: Request,
    auth: Annotated[AuthContext, Depends(ADMIN_DEPENDENCY)],
    _csrf: Annotated[None, Depends(require_csrf)],
    service: Annotated[CameraService, Depends(get_camera_service)],
) -> dict[str, Any]:
    camera = service.update_camera(
        organization_id=auth.organization_id,
        actor_user_id=auth.user.id,
        camera_id=camera_id,
        payload=payload,
        ip_address=client_ip(request),
    )
    return success_response(service.camera_response(camera).model_dump(mode="json"))


@router.post("/{camera_id}/deactivate", response_model=SuccessEnvelope[CameraResponse])
def deactivate_camera(
    camera_id: uuid.UUID,
    request: Request,
    auth: Annotated[AuthContext, Depends(ADMIN_DEPENDENCY)],
    _csrf: Annotated[None, Depends(require_csrf)],
    service: Annotated[CameraService, Depends(get_camera_service)],
) -> dict[str, Any]:
    camera = service.deactivate_camera(
        organization_id=auth.organization_id,
        actor_user_id=auth.user.id,
        camera_id=camera_id,
        ip_address=client_ip(request),
    )
    return success_response(service.camera_response(camera).model_dump(mode="json"))


@router.post("/{camera_id}/reactivate", response_model=SuccessEnvelope[CameraResponse])
def reactivate_camera(
    camera_id: uuid.UUID,
    request: Request,
    auth: Annotated[AuthContext, Depends(ADMIN_DEPENDENCY)],
    _csrf: Annotated[None, Depends(require_csrf)],
    service: Annotated[CameraService, Depends(get_camera_service)],
) -> dict[str, Any]:
    camera = service.reactivate_camera(
        organization_id=auth.organization_id,
        actor_user_id=auth.user.id,
        camera_id=camera_id,
        ip_address=client_ip(request),
    )
    return success_response(service.camera_response(camera).model_dump(mode="json"))


@router.get("/{camera_id}/health", response_model=SuccessEnvelope[CameraHealthHistoryResponse])
def get_camera_health(
    camera_id: uuid.UUID,
    auth: Annotated[AuthContext, Depends(get_current_auth)],
    service: Annotated[CameraService, Depends(get_camera_service)],
) -> dict[str, Any]:
    camera, reports = service.health_history(
        organization_id=auth.organization_id,
        camera_id=camera_id,
    )
    response = CameraHealthHistoryResponse(
        camera=service.camera_response(camera),
        reports=[service.health_report_response(report) for report in reports],
    )
    return success_response(response.model_dump(mode="json"))


@router.post(
    "/{camera_id}/zones",
    status_code=status.HTTP_201_CREATED,
    response_model=SuccessEnvelope[ZoneResponse],
)
def create_zone(
    camera_id: uuid.UUID,
    payload: ZoneCreateRequest,
    request: Request,
    auth: Annotated[AuthContext, Depends(ADMIN_DEPENDENCY)],
    _csrf: Annotated[None, Depends(require_csrf)],
    service: Annotated[CameraService, Depends(get_camera_service)],
) -> dict[str, Any]:
    zone = service.create_zone(
        organization_id=auth.organization_id,
        actor_user_id=auth.user.id,
        camera_id=camera_id,
        payload=payload,
        ip_address=client_ip(request),
    )
    return success_response(service.zone_response(zone).model_dump(mode="json"))


@router.get("/{camera_id}/zones", response_model=SuccessEnvelope[list[ZoneResponse]])
def list_zones(
    camera_id: uuid.UUID,
    auth: Annotated[AuthContext, Depends(get_current_auth)],
    service: Annotated[CameraService, Depends(get_camera_service)],
) -> dict[str, Any]:
    zones = service.list_zones(organization_id=auth.organization_id, camera_id=camera_id)
    return success_response([service.zone_response(zone).model_dump(mode="json") for zone in zones])


@router.get("/{camera_id}/zones/{zone_id}", response_model=SuccessEnvelope[ZoneResponse])
def get_zone(
    camera_id: uuid.UUID,
    zone_id: uuid.UUID,
    auth: Annotated[AuthContext, Depends(get_current_auth)],
    service: Annotated[CameraService, Depends(get_camera_service)],
) -> dict[str, Any]:
    zone = service.get_zone(
        organization_id=auth.organization_id,
        camera_id=camera_id,
        zone_id=zone_id,
    )
    return success_response(service.zone_response(zone).model_dump(mode="json"))


@router.patch("/{camera_id}/zones/{zone_id}", response_model=SuccessEnvelope[ZoneResponse])
def update_zone(
    camera_id: uuid.UUID,
    zone_id: uuid.UUID,
    payload: ZoneUpdateRequest,
    request: Request,
    auth: Annotated[AuthContext, Depends(ADMIN_DEPENDENCY)],
    _csrf: Annotated[None, Depends(require_csrf)],
    service: Annotated[CameraService, Depends(get_camera_service)],
) -> dict[str, Any]:
    zone = service.update_zone(
        organization_id=auth.organization_id,
        actor_user_id=auth.user.id,
        camera_id=camera_id,
        zone_id=zone_id,
        payload=payload,
        ip_address=client_ip(request),
    )
    return success_response(service.zone_response(zone).model_dump(mode="json"))


@router.get(
    "/{camera_id}/counting-config",
    response_model=SuccessEnvelope[CameraCountingConfigResponse],
)
def get_counting_config(
    camera_id: uuid.UUID,
    auth: Annotated[AuthContext, Depends(get_current_auth)],
    service: Annotated[CameraService, Depends(get_camera_service)],
) -> dict[str, Any]:
    response = service.counting_config(
        organization_id=auth.organization_id,
        camera_id=camera_id,
    )
    return success_response(response.model_dump(mode="json"))


@router.put(
    "/{camera_id}/counting-config",
    response_model=SuccessEnvelope[CameraCountingConfigResponse],
)
def update_counting_config(
    camera_id: uuid.UUID,
    payload: CameraCountingConfigRequest,
    request: Request,
    auth: Annotated[AuthContext, Depends(ADMIN_DEPENDENCY)],
    _csrf: Annotated[None, Depends(require_csrf)],
    service: Annotated[CameraService, Depends(get_camera_service)],
) -> dict[str, Any]:
    response = service.update_counting_config(
        organization_id=auth.organization_id,
        actor_user_id=auth.user.id,
        camera_id=camera_id,
        payload=payload,
        ip_address=client_ip(request),
    )
    return success_response(response.model_dump(mode="json"))


@router.delete("/{camera_id}/zones/{zone_id}", response_model=SuccessEnvelope[ZoneResponse])
def remove_zone(
    camera_id: uuid.UUID,
    zone_id: uuid.UUID,
    request: Request,
    auth: Annotated[AuthContext, Depends(ADMIN_DEPENDENCY)],
    _csrf: Annotated[None, Depends(require_csrf)],
    service: Annotated[CameraService, Depends(get_camera_service)],
) -> dict[str, Any]:
    zone = service.remove_zone(
        organization_id=auth.organization_id,
        actor_user_id=auth.user.id,
        camera_id=camera_id,
        zone_id=zone_id,
        ip_address=client_ip(request),
    )
    return success_response(service.zone_response(zone).model_dump(mode="json"))
