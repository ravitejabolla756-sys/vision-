from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request, status
from sqlalchemy.orm import Session

from app.api.dependencies.edge_auth import EdgeAuthContext, get_current_edge_device
from app.api.request import client_ip
from app.api.responses import success_response
from app.api.schemas.common import SuccessEnvelope
from app.api.schemas.edge import (
    EdgeDeviceResponse,
    EdgeHeartbeatRequest,
    EdgeHeartbeatResponse,
    EdgePairRequest,
    EdgePairResponse,
)
from app.core.config import Settings, get_settings
from app.db.session import get_db_session
from app.services.edge_devices import EdgeDeviceService

API_V1_PREFIX = get_settings().api_v1_prefix
router = APIRouter(prefix=f"{API_V1_PREFIX}/edge", tags=["edge"])


def get_edge_service(
    session: Annotated[Session, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> EdgeDeviceService:
    return EdgeDeviceService(session=session, settings=settings)


@router.post(
    "/pair",
    status_code=status.HTTP_201_CREATED,
    response_model=SuccessEnvelope[EdgePairResponse],
)
def pair_edge_device(
    payload: EdgePairRequest,
    request: Request,
    service: Annotated[EdgeDeviceService, Depends(get_edge_service)],
) -> dict[str, Any]:
    issued = service.pair_device(payload=payload, ip_address=client_ip(request))
    response = EdgePairResponse(
        device_id=issued.device.id,
        credential=issued.raw_credential,
        heartbeat_interval_seconds=service.settings.edge_heartbeat_interval_seconds,
        device=service.device_response(issued.device),
    )
    return success_response(response.model_dump(mode="json"))


@router.get("/me", response_model=SuccessEnvelope[EdgeDeviceResponse])
def get_edge_identity(
    edge_auth: Annotated[EdgeAuthContext, Depends(get_current_edge_device)],
    service: Annotated[EdgeDeviceService, Depends(get_edge_service)],
) -> dict[str, Any]:
    return success_response(service.device_response(edge_auth.device).model_dump(mode="json"))


@router.post("/heartbeat", response_model=SuccessEnvelope[EdgeHeartbeatResponse])
def edge_heartbeat(
    payload: EdgeHeartbeatRequest,
    request: Request,
    edge_auth: Annotated[EdgeAuthContext, Depends(get_current_edge_device)],
    service: Annotated[EdgeDeviceService, Depends(get_edge_service)],
) -> dict[str, Any]:
    acknowledged_at = service.heartbeat(
        device=edge_auth.device,
        payload=payload,
        ip_address=client_ip(request),
    )
    response = EdgeHeartbeatResponse(
        acknowledged_at=acknowledged_at,
        next_heartbeat_interval_seconds=service.settings.edge_heartbeat_interval_seconds,
        status=service.operational_status(edge_auth.device, now=acknowledged_at),
    )
    return success_response(response.model_dump(mode="json"))
