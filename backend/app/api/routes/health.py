from __future__ import annotations

from fastapi import APIRouter, Response, status

from app.api.responses import success_response
from app.core.config import get_settings
from app.services.readiness import ReadinessService

router = APIRouter()
API_V1_PREFIX = get_settings().api_v1_prefix


def health_payload() -> dict[str, str]:
    settings = get_settings()
    return {
        "status": "ok",
        "service": "visionguard-backend",
        "environment": settings.environment,
        "version": "0.1.0",
    }


@router.get("/health")
async def health_root() -> dict[str, object]:
    return success_response(health_payload())


@router.get(f"{API_V1_PREFIX}/health")
async def health_api() -> dict[str, object]:
    return success_response(health_payload())


@router.get(f"{API_V1_PREFIX}/readiness")
async def readiness(response: Response) -> dict[str, object]:
    settings = get_settings()
    result = await ReadinessService.from_settings(settings).run_checks()
    if result["status"] != "ready":
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return success_response(result)
