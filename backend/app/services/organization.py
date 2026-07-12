from __future__ import annotations

import uuid

from fastapi import status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.errors import ApiError
from app.api.schemas.organization import OrganizationUpdateRequest
from app.db.models import Organization
from app.services.audit import AuditService


class OrganizationService:
    def __init__(self, *, session: Session) -> None:
        self.session = session

    def get_current(self, organization_id: uuid.UUID) -> Organization:
        organization = self.session.scalar(
            select(Organization).where(
                Organization.id == organization_id,
                Organization.deleted_at.is_(None),
            )
        )
        if organization is None:
            raise ApiError(
                status_code=status.HTTP_404_NOT_FOUND,
                code="ORGANIZATION_NOT_FOUND",
                message="Organization was not found.",
            )
        return organization

    def update_current(
        self,
        *,
        organization_id: uuid.UUID,
        actor_user_id: uuid.UUID,
        payload: OrganizationUpdateRequest,
        ip_address: str | None,
    ) -> Organization:
        organization = self.get_current(organization_id)
        changes = payload.model_dump(exclude_unset=True)
        for field_name, value in changes.items():
            setattr(organization, field_name, value)

        AuditService.record(
            self.session,
            organization_id=organization_id,
            user_id=actor_user_id,
            action="organization_updated",
            entity_type="organization",
            entity_id=organization.id,
            actor_type="user",
            ip_address=ip_address,
            metadata={"fields": sorted(changes)},
        )
        self.session.commit()
        return organization
