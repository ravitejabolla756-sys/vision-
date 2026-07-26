from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Request, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.dependencies.auth import AuthContext, get_current_auth, require_csrf, require_roles
from app.api.dependencies.events import get_event_service
from app.api.errors import ApiError
from app.api.pagination import decode_cursor
from app.api.request import client_ip
from app.api.responses import paginated_response, success_response
from app.api.schemas.common import PaginatedEnvelope, SuccessEnvelope
from app.api.schemas.event import (
    SUPPORTED_EVENT_TYPES,
    EventActionRequest,
    EventResponse,
    FalsePositiveRequest,
    MediaAccessResponse,
)
from app.api.schemas.model_registry import EventFeedbackRequest, EventFeedbackResponse
from app.core.config import get_settings
from app.db.enums import EventStatus, EventType, UserRole
from app.db.session import get_db_session
from app.services.copilot import CopilotResponse
from app.services.events import EventService
from app.services.model_performance import ModelPerformanceService

API_V1_PREFIX = get_settings().api_v1_prefix
router = APIRouter(prefix=f"{API_V1_PREFIX}/events", tags=["events"])
STAFF_ACTION_DEPENDENCY = require_roles(UserRole.OWNER, UserRole.ADMIN, UserRole.OPERATOR)


@router.get("", response_model=PaginatedEnvelope[EventResponse])
def list_events(
    auth: Annotated[AuthContext, Depends(get_current_auth)],
    service: Annotated[EventService, Depends(get_event_service)],
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    cursor: str | None = None,
    event_type: EventType | None = None,
    lifecycle_status: EventStatus | None = None,
    camera_id: uuid.UUID | None = None,
    zone_id: uuid.UUID | None = None,
    occurred_from: datetime | None = None,
    occurred_to: datetime | None = None,
    min_confidence: Annotated[float | None, Query(ge=0, le=1)] = None,
    max_confidence: Annotated[float | None, Query(ge=0, le=1)] = None,
) -> dict[str, Any]:
    if event_type is not None and event_type.value not in SUPPORTED_EVENT_TYPES:
        raise ApiError(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            code="EVENT_TYPE_UNSUPPORTED",
            message="Event type is not supported for simulated event ingestion.",
        )
    page = service.list_events(
        organization_id=auth.organization_id,
        limit=limit,
        cursor=decode_cursor(cursor) if cursor is not None else None,
        event_type=event_type,
        lifecycle_status=lifecycle_status,
        camera_id=camera_id,
        zone_id=zone_id,
        occurred_from=occurred_from,
        occurred_to=occurred_to,
        min_confidence=min_confidence,
        max_confidence=max_confidence,
    )
    data = [service.event_response(event).model_dump(mode="json") for event in page.items]
    return paginated_response(
        data, limit=limit, next_cursor=page.next_cursor, has_more=page.has_more
    )


@router.get("/{event_id}", response_model=SuccessEnvelope[EventResponse])
def get_event(
    event_id: uuid.UUID,
    auth: Annotated[AuthContext, Depends(get_current_auth)],
    service: Annotated[EventService, Depends(get_event_service)],
) -> dict[str, Any]:
    event = service.get_event(organization_id=auth.organization_id, event_id=event_id)
    return success_response(service.event_response(event).model_dump(mode="json"))


@router.post("/{event_id}/acknowledge", response_model=SuccessEnvelope[EventResponse])
def acknowledge_event(
    event_id: uuid.UUID,
    payload: EventActionRequest,
    request: Request,
    auth: Annotated[AuthContext, Depends(STAFF_ACTION_DEPENDENCY)],
    _csrf: Annotated[None, Depends(require_csrf)],
    service: Annotated[EventService, Depends(get_event_service)],
) -> dict[str, Any]:
    event = service.acknowledge(
        organization_id=auth.organization_id,
        user_id=auth.user.id,
        event_id=event_id,
        payload=payload,
        ip_address=client_ip(request),
    )
    return success_response(service.event_response(event).model_dump(mode="json"))


@router.post("/{event_id}/resolve", response_model=SuccessEnvelope[EventResponse])
def resolve_event(
    event_id: uuid.UUID,
    payload: EventActionRequest,
    request: Request,
    auth: Annotated[AuthContext, Depends(STAFF_ACTION_DEPENDENCY)],
    _csrf: Annotated[None, Depends(require_csrf)],
    service: Annotated[EventService, Depends(get_event_service)],
) -> dict[str, Any]:
    event = service.resolve(
        organization_id=auth.organization_id,
        user_id=auth.user.id,
        event_id=event_id,
        payload=payload,
        ip_address=client_ip(request),
    )
    return success_response(service.event_response(event).model_dump(mode="json"))


@router.post("/{event_id}/false-positive", response_model=SuccessEnvelope[EventResponse])
def mark_false_positive(
    event_id: uuid.UUID,
    payload: FalsePositiveRequest,
    request: Request,
    auth: Annotated[AuthContext, Depends(STAFF_ACTION_DEPENDENCY)],
    _csrf: Annotated[None, Depends(require_csrf)],
    service: Annotated[EventService, Depends(get_event_service)],
) -> dict[str, Any]:
    event = service.mark_false_positive(
        organization_id=auth.organization_id,
        user_id=auth.user.id,
        event_id=event_id,
        payload=payload,
        ip_address=client_ip(request),
    )
    return success_response(service.event_response(event).model_dump(mode="json"))


@router.post(
    "/{event_id}/feedback",
    response_model=SuccessEnvelope[EventFeedbackResponse],
)
def record_event_feedback(
    event_id: uuid.UUID,
    payload: EventFeedbackRequest,
    request: Request,
    auth: Annotated[AuthContext, Depends(STAFF_ACTION_DEPENDENCY)],
    _csrf: Annotated[None, Depends(require_csrf)],
    session: Annotated[Session, Depends(get_db_session)],
) -> dict[str, Any]:
    service = ModelPerformanceService(session=session)
    feedback = service.record_feedback(
        organization_id=auth.organization_id,
        user_id=auth.user.id,
        event_id=event_id,
        payload=payload,
        ip_address=client_ip(request),
    )
    return success_response(service.feedback_response(feedback).model_dump(mode="json"))


@router.get(
    "/{event_id}/media/{media_id}/access",
    response_model=SuccessEnvelope[MediaAccessResponse],
)
def get_event_media_access(
    event_id: uuid.UUID,
    media_id: uuid.UUID,
    request: Request,
    auth: Annotated[AuthContext, Depends(get_current_auth)],
    service: Annotated[EventService, Depends(get_event_service)],
) -> dict[str, Any]:
    response = service.media_access(
        organization_id=auth.organization_id,
        user_id=auth.user.id,
        event_id=event_id,
        media_id=media_id,
        ip_address=client_ip(request),
    )
    return success_response(response.model_dump(mode="json"))


class CopilotSummaryRequest(BaseModel):
    force_regenerate: bool = False


@router.post(
    "/{event_id}/copilot-summary",
    response_model=SuccessEnvelope[CopilotResponse],
)
def generate_copilot_summary(
    event_id: uuid.UUID,
    payload: CopilotSummaryRequest,
    auth: Annotated[AuthContext, Depends(STAFF_ACTION_DEPENDENCY)],
    _csrf: Annotated[None, Depends(require_csrf)],
    session: Annotated[Session, Depends(get_db_session)],
) -> dict[str, Any]:
    from app.services.copilot import CopilotService

    settings = get_settings()

    # Guard: copilot is opt-in.  When disabled the platform runs normally and
    # the endpoint returns a controlled 503 – no Ollama URL or internal detail
    # is returned to the client.
    if not settings.copilot_enabled:
        raise ApiError(
            status_code=503,
            code="COPILOT_UNAVAILABLE",
            message="The AI Copilot is not enabled on this server.",
        )

    copilot_service = CopilotService(settings=settings)
    try:
        summary = copilot_service.generate_event_summary(
            session,
            event_id=event_id,
            organization_id=auth.organization_id,
            user_id=auth.user.id,
            force_regenerate=payload.force_regenerate,
        )
    except RuntimeError:
        # Provider is unreachable or failed – do not surface the Ollama URL,
        # internal host, or stack trace to the frontend.
        raise ApiError(
            status_code=503,
            code="COPILOT_UNAVAILABLE",
            message="The AI Copilot provider is currently unavailable. Please try again later.",
        ) from None
    return success_response(summary.model_dump(mode="json"))
