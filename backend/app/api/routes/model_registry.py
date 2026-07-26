from __future__ import annotations

import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request, status
from sqlalchemy.orm import Session

from app.api.dependencies.auth import AuthContext, get_current_auth, require_csrf, require_roles
from app.api.request import client_ip
from app.api.responses import success_response
from app.api.schemas.common import SuccessEnvelope
from app.api.schemas.model_registry import (
    AssignmentCreateRequest,
    AssignmentResponse,
    ModelCreateRequest,
    ModelDashboardResponse,
    ModelResponse,
    PerformanceReportRequest,
    PerformanceReportResponse,
    ReleaseTransitionRequest,
    ReleaseTransitionResponse,
    SiteCreateRequest,
    SiteResponse,
)
from app.core.config import get_settings
from app.db.enums import UserRole
from app.db.session import get_db_session
from app.services.model_performance import ModelPerformanceService
from app.services.model_registry import ModelRegistryService

router = APIRouter(prefix=f"{get_settings().api_v1_prefix}/model-registry", tags=["model-registry"])
ADMIN_DEPENDENCY = require_roles(UserRole.OWNER, UserRole.ADMIN)


def get_model_registry_service(
    session: Annotated[Session, Depends(get_db_session)],
) -> ModelRegistryService:
    return ModelRegistryService(session=session)


def get_model_performance_service(
    session: Annotated[Session, Depends(get_db_session)],
) -> ModelPerformanceService:
    return ModelPerformanceService(session=session)


@router.get("/sites", response_model=SuccessEnvelope[list[SiteResponse]])
def list_sites(
    auth: Annotated[AuthContext, Depends(get_current_auth)],
    service: Annotated[ModelRegistryService, Depends(get_model_registry_service)],
) -> dict[str, Any]:
    return success_response(
        [
            service.site_response(item).model_dump(mode="json")
            for item in service.list_sites(organization_id=auth.organization_id)
        ]
    )


@router.post(
    "/sites", status_code=status.HTTP_201_CREATED, response_model=SuccessEnvelope[SiteResponse]
)
def create_site(
    payload: SiteCreateRequest,
    request: Request,
    auth: Annotated[AuthContext, Depends(ADMIN_DEPENDENCY)],
    _csrf: Annotated[None, Depends(require_csrf)],
    service: Annotated[ModelRegistryService, Depends(get_model_registry_service)],
) -> dict[str, Any]:
    item = service.create_site(
        organization_id=auth.organization_id,
        user_id=auth.user.id,
        payload=payload,
        ip_address=client_ip(request),
    )
    return success_response(service.site_response(item).model_dump(mode="json"))


@router.get("/models", response_model=SuccessEnvelope[list[ModelResponse]])
def list_models(
    auth: Annotated[AuthContext, Depends(get_current_auth)],
    service: Annotated[ModelRegistryService, Depends(get_model_registry_service)],
) -> dict[str, Any]:
    return success_response(
        [
            service.model_response(item).model_dump(mode="json")
            for item in service.list_models(organization_id=auth.organization_id)
        ]
    )


@router.post(
    "/models", status_code=status.HTTP_201_CREATED, response_model=SuccessEnvelope[ModelResponse]
)
def register_model(
    payload: ModelCreateRequest,
    request: Request,
    auth: Annotated[AuthContext, Depends(ADMIN_DEPENDENCY)],
    _csrf: Annotated[None, Depends(require_csrf)],
    service: Annotated[ModelRegistryService, Depends(get_model_registry_service)],
) -> dict[str, Any]:
    item = service.create_model(
        organization_id=auth.organization_id,
        user_id=auth.user.id,
        payload=payload,
        ip_address=client_ip(request),
    )
    return success_response(service.model_response(item).model_dump(mode="json"))


@router.get("/models/{model_id}", response_model=SuccessEnvelope[ModelResponse])
def get_model(
    model_id: uuid.UUID,
    auth: Annotated[AuthContext, Depends(get_current_auth)],
    service: Annotated[ModelRegistryService, Depends(get_model_registry_service)],
) -> dict[str, Any]:
    item = service.get_model(organization_id=auth.organization_id, model_id=model_id)
    return success_response(service.model_response(item).model_dump(mode="json"))


@router.post(
    "/models/{model_id}/transitions", response_model=SuccessEnvelope[ReleaseTransitionResponse]
)
def transition_model(
    model_id: uuid.UUID,
    payload: ReleaseTransitionRequest,
    request: Request,
    auth: Annotated[AuthContext, Depends(ADMIN_DEPENDENCY)],
    _csrf: Annotated[None, Depends(require_csrf)],
    service: Annotated[ModelRegistryService, Depends(get_model_registry_service)],
) -> dict[str, Any]:
    item = service.transition_model(
        organization_id=auth.organization_id,
        user_id=auth.user.id,
        model_id=model_id,
        payload=payload,
        ip_address=client_ip(request),
    )
    return success_response(service.transition_response(item).model_dump(mode="json"))


@router.get("/assignments", response_model=SuccessEnvelope[list[AssignmentResponse]])
def list_assignments(
    auth: Annotated[AuthContext, Depends(get_current_auth)],
    service: Annotated[ModelRegistryService, Depends(get_model_registry_service)],
    active_only: bool = False,
) -> dict[str, Any]:
    return success_response(
        [
            service.assignment_response(item).model_dump(mode="json")
            for item in service.list_assignments(
                organization_id=auth.organization_id, active_only=active_only
            )
        ]
    )


@router.post(
    "/assignments",
    status_code=status.HTTP_201_CREATED,
    response_model=SuccessEnvelope[AssignmentResponse],
)
def create_assignment(
    payload: AssignmentCreateRequest,
    request: Request,
    auth: Annotated[AuthContext, Depends(ADMIN_DEPENDENCY)],
    _csrf: Annotated[None, Depends(require_csrf)],
    service: Annotated[ModelRegistryService, Depends(get_model_registry_service)],
) -> dict[str, Any]:
    item = service.create_assignment(
        organization_id=auth.organization_id,
        user_id=auth.user.id,
        payload=payload,
        ip_address=client_ip(request),
    )
    return success_response(service.assignment_response(item).model_dump(mode="json"))


@router.post(
    "/assignments/{assignment_id}/rollback", response_model=SuccessEnvelope[AssignmentResponse]
)
def rollback_assignment(
    assignment_id: uuid.UUID,
    request: Request,
    auth: Annotated[AuthContext, Depends(ADMIN_DEPENDENCY)],
    _csrf: Annotated[None, Depends(require_csrf)],
    service: Annotated[ModelRegistryService, Depends(get_model_registry_service)],
) -> dict[str, Any]:
    item = service.rollback_assignment(
        organization_id=auth.organization_id,
        user_id=auth.user.id,
        assignment_id=assignment_id,
        ip_address=client_ip(request),
    )
    return success_response(service.assignment_response(item).model_dump(mode="json"))


@router.get("/performance-reports", response_model=SuccessEnvelope[list[PerformanceReportResponse]])
def list_performance_reports(
    auth: Annotated[AuthContext, Depends(get_current_auth)],
    service: Annotated[ModelPerformanceService, Depends(get_model_performance_service)],
) -> dict[str, Any]:
    return success_response(
        [
            service.performance_response(item).model_dump(mode="json")
            for item in service.list_performance(organization_id=auth.organization_id)
        ]
    )


@router.post(
    "/performance-reports",
    status_code=status.HTTP_201_CREATED,
    response_model=SuccessEnvelope[PerformanceReportResponse],
)
def create_performance_report(
    request: Request,
    payload: PerformanceReportRequest,
    auth: Annotated[AuthContext, Depends(ADMIN_DEPENDENCY)],
    _csrf: Annotated[None, Depends(require_csrf)],
    service: Annotated[ModelPerformanceService, Depends(get_model_performance_service)],
) -> dict[str, Any]:
    item = service.record_performance(
        organization_id=auth.organization_id,
        payload=payload,
        actor_user_id=auth.user.id,
        ip_address=client_ip(request),
    )
    return success_response(service.performance_response(item).model_dump(mode="json"))


@router.get("/dashboard", response_model=SuccessEnvelope[ModelDashboardResponse])
def model_dashboard(
    auth: Annotated[AuthContext, Depends(get_current_auth)],
    service: Annotated[ModelPerformanceService, Depends(get_model_performance_service)],
) -> dict[str, Any]:
    return success_response(
        service.dashboard(organization_id=auth.organization_id).model_dump(mode="json")
    )
