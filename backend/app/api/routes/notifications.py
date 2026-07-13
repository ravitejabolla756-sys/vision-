from __future__ import annotations

import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query

from app.api.dependencies.auth import AuthContext, get_current_auth, require_csrf
from app.api.dependencies.notifications import get_notification_service
from app.api.pagination import decode_cursor
from app.api.responses import paginated_response, success_response
from app.api.schemas.common import PaginatedEnvelope, SuccessEnvelope
from app.api.schemas.notifications import (
    NotificationResponse,
    UnreadCountResponse,
)
from app.core.config import get_settings
from app.db.enums import EventSeverity
from app.services.notifications import NotificationService

API_V1_PREFIX = get_settings().api_v1_prefix
router = APIRouter(prefix=f"{API_V1_PREFIX}/notifications", tags=["notifications"])


@router.get("", response_model=PaginatedEnvelope[NotificationResponse])
def list_notifications(
    auth: Annotated[AuthContext, Depends(get_current_auth)],
    service: Annotated[NotificationService, Depends(get_notification_service)],
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    cursor: str | None = None,
    unread_only: bool = False,
    event_type: str | None = None,
    severity: EventSeverity | None = None,
) -> dict[str, Any]:
    page = service.list_notifications(
        organization_id=auth.organization_id,
        recipient_user_id=auth.user.id,
        limit=limit,
        cursor=decode_cursor(cursor) if cursor else None,
        unread_only=unread_only,
        event_type=event_type,
        severity=severity,
    )
    data = [service.response(notification).model_dump(mode="json") for notification in page.items]
    return paginated_response(
        data, limit=limit, next_cursor=page.next_cursor, has_more=page.has_more
    )


@router.get("/unread-count", response_model=SuccessEnvelope[UnreadCountResponse])
def unread_count(
    auth: Annotated[AuthContext, Depends(get_current_auth)],
    service: Annotated[NotificationService, Depends(get_notification_service)],
) -> dict[str, Any]:
    response = UnreadCountResponse(
        unread_count=service.unread_count(
            organization_id=auth.organization_id,
            recipient_user_id=auth.user.id,
        )
    )
    return success_response(response.model_dump(mode="json"))


@router.get("/{notification_id}", response_model=SuccessEnvelope[NotificationResponse])
def get_notification(
    notification_id: uuid.UUID,
    auth: Annotated[AuthContext, Depends(get_current_auth)],
    service: Annotated[NotificationService, Depends(get_notification_service)],
) -> dict[str, Any]:
    notification = service.get_notification(
        organization_id=auth.organization_id,
        recipient_user_id=auth.user.id,
        notification_id=notification_id,
    )
    return success_response(service.response(notification).model_dump(mode="json"))


@router.post("/{notification_id}/read", response_model=SuccessEnvelope[NotificationResponse])
def mark_notification_read(
    notification_id: uuid.UUID,
    auth: Annotated[AuthContext, Depends(get_current_auth)],
    _csrf: Annotated[None, Depends(require_csrf)],
    service: Annotated[NotificationService, Depends(get_notification_service)],
) -> dict[str, Any]:
    notification = service.mark_read(
        organization_id=auth.organization_id,
        recipient_user_id=auth.user.id,
        notification_id=notification_id,
    )
    return success_response(service.response(notification).model_dump(mode="json"))


@router.post("/read-all", response_model=SuccessEnvelope[dict[str, int]])
def mark_all_notifications_read(
    auth: Annotated[AuthContext, Depends(get_current_auth)],
    _csrf: Annotated[None, Depends(require_csrf)],
    service: Annotated[NotificationService, Depends(get_notification_service)],
) -> dict[str, Any]:
    updated_count = service.mark_all_read(
        organization_id=auth.organization_id,
        recipient_user_id=auth.user.id,
    )
    return success_response({"updated_count": updated_count})
