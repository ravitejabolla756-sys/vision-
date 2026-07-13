from __future__ import annotations

import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Request

from app.api.dependencies.auth import AuthContext, get_current_auth, require_csrf, require_roles
from app.api.pagination import decode_cursor
from app.api.request import client_ip
from app.api.responses import paginated_response, success_response
from app.api.schemas.common import PaginatedEnvelope, SuccessEnvelope
from app.api.schemas.notifications import (
    AlertRuleCreateRequest,
    AlertRuleResponse,
    AlertRuleUpdateRequest,
)
from app.core.config import get_settings
from app.db.enums import UserRole
from app.db.session import get_db_session
from app.services.alert_rules import AlertRuleService

API_V1_PREFIX = get_settings().api_v1_prefix
router = APIRouter(prefix=f"{API_V1_PREFIX}/alert-rules", tags=["alert-rules"])
RULE_MUTATION_DEPENDENCY = require_roles(UserRole.OWNER, UserRole.ADMIN)


def get_alert_rule_service(
    session: Annotated[Any, Depends(get_db_session)],
) -> AlertRuleService:
    return AlertRuleService(session=session)


@router.post("", response_model=SuccessEnvelope[AlertRuleResponse], status_code=201)
def create_alert_rule(
    payload: AlertRuleCreateRequest,
    request: Request,
    auth: Annotated[AuthContext, Depends(RULE_MUTATION_DEPENDENCY)],
    _csrf: Annotated[None, Depends(require_csrf)],
    service: Annotated[AlertRuleService, Depends(get_alert_rule_service)],
) -> dict[str, Any]:
    rule = service.create_rule(
        organization_id=auth.organization_id,
        actor_user_id=auth.user.id,
        payload=payload,
        ip_address=client_ip(request),
    )
    return success_response(service.response(rule).model_dump(mode="json"))


@router.get("", response_model=PaginatedEnvelope[AlertRuleResponse])
def list_alert_rules(
    auth: Annotated[AuthContext, Depends(get_current_auth)],
    service: Annotated[AlertRuleService, Depends(get_alert_rule_service)],
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    cursor: str | None = None,
) -> dict[str, Any]:
    page = service.list_rules(
        organization_id=auth.organization_id,
        limit=limit,
        cursor=decode_cursor(cursor) if cursor else None,
    )
    data = [service.response(rule).model_dump(mode="json") for rule in page.items]
    return paginated_response(
        data, limit=limit, next_cursor=page.next_cursor, has_more=page.has_more
    )


@router.get("/{rule_id}", response_model=SuccessEnvelope[AlertRuleResponse])
def get_alert_rule(
    rule_id: uuid.UUID,
    auth: Annotated[AuthContext, Depends(get_current_auth)],
    service: Annotated[AlertRuleService, Depends(get_alert_rule_service)],
) -> dict[str, Any]:
    rule = service.get_rule(organization_id=auth.organization_id, rule_id=rule_id)
    return success_response(service.response(rule).model_dump(mode="json"))


@router.patch("/{rule_id}", response_model=SuccessEnvelope[AlertRuleResponse])
def update_alert_rule(
    rule_id: uuid.UUID,
    payload: AlertRuleUpdateRequest,
    request: Request,
    auth: Annotated[AuthContext, Depends(RULE_MUTATION_DEPENDENCY)],
    _csrf: Annotated[None, Depends(require_csrf)],
    service: Annotated[AlertRuleService, Depends(get_alert_rule_service)],
) -> dict[str, Any]:
    rule = service.update_rule(
        organization_id=auth.organization_id,
        actor_user_id=auth.user.id,
        rule_id=rule_id,
        payload=payload,
        ip_address=client_ip(request),
    )
    return success_response(service.response(rule).model_dump(mode="json"))


@router.post("/{rule_id}/deactivate", response_model=SuccessEnvelope[AlertRuleResponse])
def deactivate_alert_rule(
    rule_id: uuid.UUID,
    request: Request,
    auth: Annotated[AuthContext, Depends(RULE_MUTATION_DEPENDENCY)],
    _csrf: Annotated[None, Depends(require_csrf)],
    service: Annotated[AlertRuleService, Depends(get_alert_rule_service)],
) -> dict[str, Any]:
    rule = service.set_enabled(
        organization_id=auth.organization_id,
        actor_user_id=auth.user.id,
        rule_id=rule_id,
        enabled=False,
        ip_address=client_ip(request),
    )
    return success_response(service.response(rule).model_dump(mode="json"))


@router.post("/{rule_id}/reactivate", response_model=SuccessEnvelope[AlertRuleResponse])
def reactivate_alert_rule(
    rule_id: uuid.UUID,
    request: Request,
    auth: Annotated[AuthContext, Depends(RULE_MUTATION_DEPENDENCY)],
    _csrf: Annotated[None, Depends(require_csrf)],
    service: Annotated[AlertRuleService, Depends(get_alert_rule_service)],
) -> dict[str, Any]:
    rule = service.set_enabled(
        organization_id=auth.organization_id,
        actor_user_id=auth.user.id,
        rule_id=rule_id,
        enabled=True,
        ip_address=client_ip(request),
    )
    return success_response(service.response(rule).model_dump(mode="json"))
