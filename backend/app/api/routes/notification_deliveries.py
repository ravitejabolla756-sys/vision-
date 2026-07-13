from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query

from app.api.dependencies.auth import AuthContext, require_roles
from app.api.dependencies.notifications import get_notification_service
from app.api.responses import success_response
from app.api.schemas.common import SuccessEnvelope
from app.api.schemas.notifications import NotificationDeliveryResponse
from app.core.config import get_settings
from app.db.enums import UserRole
from app.services.notifications import NotificationService

API_V1_PREFIX = get_settings().api_v1_prefix
router = APIRouter(prefix=f"{API_V1_PREFIX}/notification-deliveries", tags=["notifications"])
DELIVERY_READ_DEPENDENCY = require_roles(UserRole.OWNER, UserRole.ADMIN)


@router.get("", response_model=SuccessEnvelope[list[NotificationDeliveryResponse]])
def list_notification_deliveries(
    auth: Annotated[AuthContext, Depends(DELIVERY_READ_DEPENDENCY)],
    service: Annotated[NotificationService, Depends(get_notification_service)],
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> dict[str, Any]:
    deliveries = service.list_deliveries(organization_id=auth.organization_id, limit=limit)
    return success_response(
        [service.delivery_response(delivery).model_dump(mode="json") for delivery in deliveries]
    )
