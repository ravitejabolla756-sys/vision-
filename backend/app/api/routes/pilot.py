from __future__ import annotations

import csv
import io
import json
import uuid
from datetime import UTC, datetime, timedelta
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Request, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.api.dependencies.auth import AuthContext, get_current_auth, require_csrf, require_roles
from app.api.dependencies.events import get_event_service
from app.api.errors import ApiError
from app.api.request import client_ip
from app.api.responses import success_response
from app.api.schemas.common import SuccessEnvelope
from app.api.schemas.pilot import (
    DemoDashboardResponse,
    DemoSessionCreateRequest,
    DemoSessionResponse,
    FounderMetricsResponse,
    MissedEventFeedbackRequest,
    MissedEventFeedbackResponse,
    OnboardingAttestationRequest,
    PilotDashboardResponse,
    PilotOnboardingResponse,
    PilotReportResponse,
    PilotWorkspaceResponse,
    PilotWorkspaceUpsertRequest,
)
from app.core.config import Settings, get_settings
from app.db.enums import DemoSessionStatus, EventDataOrigin, EventStatus, UserRole
from app.db.models import Event
from app.db.session import get_db_session
from app.services.events import EventService
from app.services.pilot import PilotService
from app.services.pilot_metrics import PilotMetricsService, utc_now

router = APIRouter(prefix=f"{get_settings().api_v1_prefix}/pilot", tags=["pilot"])
internal_router = APIRouter(prefix=f"{get_settings().api_v1_prefix}/internal", tags=["internal"])
ADMIN_DEPENDENCY = require_roles(UserRole.OWNER, UserRole.ADMIN)
OPERATOR_DEPENDENCY = require_roles(UserRole.OWNER, UserRole.ADMIN, UserRole.OPERATOR)


def get_pilot_service(
    session: Annotated[Session, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> PilotService:
    return PilotService(session=session, settings=settings)


def get_pilot_metrics_service(
    session: Annotated[Session, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> PilotMetricsService:
    return PilotMetricsService(session=session, settings=settings)


@router.get("/workspace", response_model=SuccessEnvelope[PilotWorkspaceResponse])
def get_pilot_workspace(
    auth: Annotated[AuthContext, Depends(get_current_auth)],
    service: Annotated[PilotService, Depends(get_pilot_service)],
) -> dict[str, Any]:
    workspace = service.get_workspace(organization_id=auth.organization_id)
    return success_response(service.workspace_response(workspace).model_dump(mode="json"))


@router.put("/workspace", response_model=SuccessEnvelope[PilotWorkspaceResponse])
def upsert_pilot_workspace(
    payload: PilotWorkspaceUpsertRequest,
    request: Request,
    auth: Annotated[AuthContext, Depends(ADMIN_DEPENDENCY)],
    _csrf: Annotated[None, Depends(require_csrf)],
    service: Annotated[PilotService, Depends(get_pilot_service)],
) -> dict[str, Any]:
    workspace = service.upsert_workspace(
        organization_id=auth.organization_id,
        user_id=auth.user.id,
        payload=payload,
        ip_address=client_ip(request),
    )
    return success_response(service.workspace_response(workspace).model_dump(mode="json"))


@router.post("/activity", response_model=SuccessEnvelope[dict[str, bool]])
def record_pilot_activity(
    auth: Annotated[AuthContext, Depends(get_current_auth)],
    _csrf: Annotated[None, Depends(require_csrf)],
    service: Annotated[PilotService, Depends(get_pilot_service)],
) -> dict[str, Any]:
    activity = service.record_activity(
        organization_id=auth.organization_id,
        user_id=auth.user.id,
    )
    return success_response({"recorded": activity is not None})


@router.get("/dashboard", response_model=SuccessEnvelope[PilotDashboardResponse])
def pilot_dashboard(
    auth: Annotated[AuthContext, Depends(get_current_auth)],
    service: Annotated[PilotService, Depends(get_pilot_service)],
    metrics_service: Annotated[PilotMetricsService, Depends(get_pilot_metrics_service)],
    range_start: Annotated[datetime | None, Query(alias="from")] = None,
    range_end: Annotated[datetime | None, Query(alias="to")] = None,
) -> dict[str, Any]:
    workspace = service.get_workspace(organization_id=auth.organization_id)
    start, end = metrics_service.resolve_range(
        workspace, range_start=range_start, range_end=range_end
    )
    metrics = metrics_service.usage(workspace=workspace, range_start=start, range_end=end)
    response = PilotDashboardResponse(
        workspace=service.workspace_response(workspace),
        metrics=metrics,
        pilot_health=metrics_service.health(workspace, metrics),
        measured_at=utc_now(),
    )
    return success_response(response.model_dump(mode="json"))


@router.get("/report", response_model=SuccessEnvelope[PilotReportResponse])
def pilot_report(
    auth: Annotated[AuthContext, Depends(get_current_auth)],
    service: Annotated[PilotService, Depends(get_pilot_service)],
    metrics_service: Annotated[PilotMetricsService, Depends(get_pilot_metrics_service)],
    range_start: Annotated[datetime | None, Query(alias="from")] = None,
    range_end: Annotated[datetime | None, Query(alias="to")] = None,
) -> dict[str, Any]:
    report = _build_report(
        auth=auth,
        service=service,
        metrics_service=metrics_service,
        range_start=range_start,
        range_end=range_end,
    )
    return success_response(report.model_dump(mode="json"))


@router.get("/report.csv")
def pilot_report_csv(
    auth: Annotated[AuthContext, Depends(get_current_auth)],
    service: Annotated[PilotService, Depends(get_pilot_service)],
    metrics_service: Annotated[PilotMetricsService, Depends(get_pilot_metrics_service)],
    range_start: Annotated[datetime | None, Query(alias="from")] = None,
    range_end: Annotated[datetime | None, Query(alias="to")] = None,
) -> Response:
    report = _build_report(
        auth=auth,
        service=service,
        metrics_service=metrics_service,
        range_start=range_start,
        range_end=range_end,
    )
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["metric", "value"])
    rows: list[tuple[str, object]] = [
        ("report_version", report.report_version),
        ("pilot_name", report.pilot_scope.name),
        ("site", report.pilot_scope.site_name),
        ("pilot_status", report.pilot_scope.status),
        ("start", report.metrics.range_start.isoformat()),
        ("end", report.metrics.range_end.isoformat()),
        ("detection_packs", " | ".join(report.pilot_scope.enabled_detection_packs)),
        ("camera_count", report.metrics.camera_count),
        ("processing_hours", report.metrics.processing_hours),
        ("verified_events", report.metrics.verified_events),
        ("false_positives", report.metrics.false_positives),
        ("wrong_count_feedback", report.metrics.wrong_counts),
        ("count_mae", report.metrics.count_mae),
        ("average_response_seconds", report.metrics.average_response_seconds),
        ("camera_uptime_percent", report.metrics.camera_uptime_percent),
        ("edge_agent_uptime_percent", report.metrics.edge_agent_uptime_percent),
        ("operator_feedback", json.dumps(report.operator_feedback, sort_keys=True)),
        ("known_limitations", " | ".join(report.known_limitations)),
        ("next_recommended_step", report.next_recommended_deployment_step),
    ]
    writer.writerows(rows)
    return Response(
        content=output.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="vision-os-pilot-report.csv"'},
    )


@router.get("/onboarding", response_model=SuccessEnvelope[PilotOnboardingResponse])
def pilot_onboarding(
    auth: Annotated[AuthContext, Depends(get_current_auth)],
    service: Annotated[PilotService, Depends(get_pilot_service)],
) -> dict[str, Any]:
    return success_response(
        service.onboarding(organization_id=auth.organization_id).model_dump(mode="json")
    )


@router.post("/onboarding/attest", response_model=SuccessEnvelope[PilotOnboardingResponse])
def attest_pilot_onboarding(
    payload: OnboardingAttestationRequest,
    request: Request,
    auth: Annotated[AuthContext, Depends(ADMIN_DEPENDENCY)],
    _csrf: Annotated[None, Depends(require_csrf)],
    service: Annotated[PilotService, Depends(get_pilot_service)],
) -> dict[str, Any]:
    service.attest_onboarding(
        organization_id=auth.organization_id,
        user_id=auth.user.id,
        payload=payload,
        ip_address=client_ip(request),
    )
    return success_response(
        service.onboarding(organization_id=auth.organization_id).model_dump(mode="json")
    )


@router.post(
    "/missed-event-feedback",
    status_code=status.HTTP_201_CREATED,
    response_model=SuccessEnvelope[MissedEventFeedbackResponse],
)
def record_missed_event_feedback(
    payload: MissedEventFeedbackRequest,
    request: Request,
    auth: Annotated[AuthContext, Depends(OPERATOR_DEPENDENCY)],
    _csrf: Annotated[None, Depends(require_csrf)],
    service: Annotated[PilotService, Depends(get_pilot_service)],
) -> dict[str, Any]:
    item = service.record_missed_event(
        organization_id=auth.organization_id,
        user_id=auth.user.id,
        payload=payload,
        ip_address=client_ip(request),
    )
    return success_response(service.missed_feedback_response(item).model_dump(mode="json"))


@router.post(
    "/demo-sessions",
    status_code=status.HTTP_201_CREATED,
    response_model=SuccessEnvelope[DemoSessionResponse],
)
def create_demo_session(
    payload: DemoSessionCreateRequest,
    request: Request,
    auth: Annotated[AuthContext, Depends(ADMIN_DEPENDENCY)],
    _csrf: Annotated[None, Depends(require_csrf)],
    service: Annotated[PilotService, Depends(get_pilot_service)],
) -> dict[str, Any]:
    item = service.create_demo_session(
        organization_id=auth.organization_id,
        user_id=auth.user.id,
        approved_asset_id=payload.approved_asset_id,
        camera_id=payload.camera_id,
        ip_address=client_ip(request),
    )
    return success_response(service.demo_response(item).model_dump(mode="json"))


@router.get("/demo", response_model=SuccessEnvelope[DemoDashboardResponse])
def demo_dashboard(
    auth: Annotated[AuthContext, Depends(get_current_auth)],
    service: Annotated[PilotService, Depends(get_pilot_service)],
    event_service: Annotated[EventService, Depends(get_event_service)],
    session: Annotated[Session, Depends(get_db_session)],
) -> dict[str, Any]:
    demo = service.get_demo_session(organization_id=auth.organization_id)
    events = (
        []
        if demo.status == DemoSessionStatus.RESET
        else list(
            session.scalars(
                select(Event)
                .where(
                    Event.organization_id == auth.organization_id,
                    Event.demo_session_id == demo.id,
                    Event.data_origin == EventDataOrigin.DEMO,
                    Event.status != EventStatus.ARCHIVED,
                )
                .options(selectinload(Event.media_items), selectinload(Event.actions))
                .order_by(Event.occurred_at.desc())
            )
        )
    )
    person_values = [item.person_count for item in events if item.person_count is not None]
    vehicle_values = [
        value
        for item in events
        if isinstance((value := (item.event_metadata or {}).get("vehicle_count")), int)
    ]
    response = DemoDashboardResponse(
        session=service.demo_response(demo),
        events=[event_service.event_response(item).model_dump(mode="json") for item in events],
        person_count=max(person_values) if person_values else None,
        vehicle_count=max(vehicle_values) if vehicle_values else None,
        workflow_note=(
            "Demo data comes only from the configured approved local asset. "
            "It is isolated from live pilot metrics and live notifications."
        ),
    )
    return success_response(response.model_dump(mode="json"))


@router.post(
    "/demo-sessions/{demo_session_id}/complete",
    response_model=SuccessEnvelope[DemoSessionResponse],
)
def complete_demo_session(
    demo_session_id: uuid.UUID,
    request: Request,
    auth: Annotated[AuthContext, Depends(ADMIN_DEPENDENCY)],
    _csrf: Annotated[None, Depends(require_csrf)],
    service: Annotated[PilotService, Depends(get_pilot_service)],
) -> dict[str, Any]:
    item = service.complete_demo_session(
        organization_id=auth.organization_id,
        user_id=auth.user.id,
        demo_session_id=demo_session_id,
        ip_address=client_ip(request),
    )
    return success_response(service.demo_response(item).model_dump(mode="json"))


@router.post(
    "/demo-sessions/{demo_session_id}/reset",
    response_model=SuccessEnvelope[DemoSessionResponse],
)
def reset_demo_session(
    demo_session_id: uuid.UUID,
    request: Request,
    auth: Annotated[AuthContext, Depends(ADMIN_DEPENDENCY)],
    _csrf: Annotated[None, Depends(require_csrf)],
    service: Annotated[PilotService, Depends(get_pilot_service)],
) -> dict[str, Any]:
    item = service.reset_demo_session(
        organization_id=auth.organization_id,
        user_id=auth.user.id,
        demo_session_id=demo_session_id,
        ip_address=client_ip(request),
    )
    return success_response(service.demo_response(item).model_dump(mode="json"))


@internal_router.get("/founder-metrics", response_model=SuccessEnvelope[FounderMetricsResponse])
def founder_metrics(
    auth: Annotated[AuthContext, Depends(get_current_auth)],
    settings: Annotated[Settings, Depends(get_settings)],
    metrics_service: Annotated[PilotMetricsService, Depends(get_pilot_metrics_service)],
    range_end: datetime | None = None,
) -> dict[str, Any]:
    if (
        not settings.founder_metrics_enabled
        or auth.user.email.lower() not in settings.founder_metrics_emails
    ):
        raise ApiError(
            status_code=status.HTTP_404_NOT_FOUND,
            code="INTERNAL_METRICS_NOT_FOUND",
            message="Resource was not found.",
        )
    if range_end is None:
        end = utc_now()
    elif range_end.tzinfo is None:
        end = range_end.replace(tzinfo=UTC)
    else:
        end = range_end.astimezone(UTC)
    start = end - timedelta(days=7)
    response = metrics_service.founder_metrics(range_start=start, range_end=end)
    return success_response(response.model_dump(mode="json"))


def _build_report(
    *,
    auth: AuthContext,
    service: PilotService,
    metrics_service: PilotMetricsService,
    range_start: datetime | None,
    range_end: datetime | None,
) -> PilotReportResponse:
    workspace = service.get_workspace(organization_id=auth.organization_id)
    start, end = metrics_service.resolve_range(
        workspace, range_start=range_start, range_end=range_end
    )
    metrics = metrics_service.usage(workspace=workspace, range_start=start, range_end=end)
    return PilotReportResponse(
        report_version="pilot-report-v1",
        generated_at=utc_now(),
        pilot_scope=service.workspace_response(workspace),
        hardware=service.workspace_response(workspace).hardware_profile,
        time_range={"from": start, "to": end},
        metrics=metrics,
        operator_feedback=metrics_service.feedback_distribution(
            workspace=workspace, range_start=start, range_end=end
        ),
        known_limitations=workspace.known_limitations,
        next_recommended_deployment_step=metrics_service.recommendation(metrics),
        metrics_source_note=(
            "All values are derived from stored camera health, Edge heartbeats, live events, "
            "operator actions, and explicit feedback. Missing measurements remain null."
        ),
    )
