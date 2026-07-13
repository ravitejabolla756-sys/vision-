from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request

from app.api.dependencies.notifications import get_notification_service
from app.api.responses import success_response
from app.api.schemas.common import SuccessEnvelope
from app.core.config import get_settings
from app.services.notifications import NotificationService

API_V1_PREFIX = get_settings().api_v1_prefix
router = APIRouter(prefix=f"{API_V1_PREFIX}/webhooks", tags=["webhooks"])


@router.post("/resend", response_model=SuccessEnvelope[dict[str, str]], status_code=202)
async def resend_webhook(
    request: Request,
    service: Annotated[NotificationService, Depends(get_notification_service)],
) -> dict[str, Any]:
    raw_body = await request.body()
    service.process_resend_webhook(
        raw_body=raw_body,
        headers={key.lower(): value for key, value in request.headers.items()},
    )
    return success_response({"status": "accepted"})
