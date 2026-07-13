from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Query

from app.api.dependencies.auth import AuthContext, get_current_auth
from app.api.dependencies.metrics import get_metric_service
from app.api.responses import success_response
from app.api.schemas.common import SuccessEnvelope
from app.api.schemas.metrics import (
    MetricBreakdownResponse,
    MetricCurrentResponse,
    MetricSummaryResponse,
    MetricTimeseriesResponse,
)
from app.core.config import get_settings
from app.db.enums import MetricType
from app.services.metrics import MetricService

API_V1_PREFIX = get_settings().api_v1_prefix
router = APIRouter(prefix=f"{API_V1_PREFIX}/metrics", tags=["metrics"])


@router.get("/current", response_model=SuccessEnvelope[MetricCurrentResponse])
def current_metrics(
    auth: Annotated[AuthContext, Depends(get_current_auth)],
    service: Annotated[MetricService, Depends(get_metric_service)],
    camera_id: uuid.UUID | None = None,
    zone_id: uuid.UUID | None = None,
) -> dict[str, Any]:
    response = service.current(
        organization_id=auth.organization_id,
        camera_id=camera_id,
        zone_id=zone_id,
    )
    return success_response(response.model_dump(mode="json"))


@router.get("/summary", response_model=SuccessEnvelope[MetricSummaryResponse])
def metric_summary(
    auth: Annotated[AuthContext, Depends(get_current_auth)],
    service: Annotated[MetricService, Depends(get_metric_service)],
    from_timestamp: Annotated[datetime, Query(alias="from")],
    to_timestamp: Annotated[datetime, Query(alias="to")],
    camera_id: uuid.UUID | None = None,
    zone_id: uuid.UUID | None = None,
) -> dict[str, Any]:
    response = service.summary(
        organization_id=auth.organization_id,
        from_timestamp=from_timestamp,
        to_timestamp=to_timestamp,
        camera_id=camera_id,
        zone_id=zone_id,
    )
    return success_response(response.model_dump(mode="json"))


@router.get("/timeseries", response_model=SuccessEnvelope[MetricTimeseriesResponse])
def metric_timeseries(
    auth: Annotated[AuthContext, Depends(get_current_auth)],
    service: Annotated[MetricService, Depends(get_metric_service)],
    metric_type: MetricType,
    from_timestamp: Annotated[datetime, Query(alias="from")],
    to_timestamp: Annotated[datetime, Query(alias="to")],
    interval_seconds: Annotated[int, Query(ge=1, le=86400)] = 60,
    camera_id: uuid.UUID | None = None,
    zone_id: uuid.UUID | None = None,
) -> dict[str, Any]:
    response = service.timeseries(
        organization_id=auth.organization_id,
        metric_type=metric_type,
        from_timestamp=from_timestamp,
        to_timestamp=to_timestamp,
        interval_seconds=interval_seconds,
        camera_id=camera_id,
        zone_id=zone_id,
    )
    return success_response(response.model_dump(mode="json"))


@router.get("/breakdown", response_model=SuccessEnvelope[MetricBreakdownResponse])
def metric_breakdown(
    auth: Annotated[AuthContext, Depends(get_current_auth)],
    service: Annotated[MetricService, Depends(get_metric_service)],
    from_timestamp: Annotated[datetime, Query(alias="from")],
    to_timestamp: Annotated[datetime, Query(alias="to")],
    group_by: Literal["camera", "zone"] = "camera",
) -> dict[str, Any]:
    response = service.breakdown(
        organization_id=auth.organization_id,
        from_timestamp=from_timestamp,
        to_timestamp=to_timestamp,
        group_by=group_by,
    )
    return success_response(response.model_dump(mode="json"))
