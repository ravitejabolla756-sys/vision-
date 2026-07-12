from __future__ import annotations

import uuid
from dataclasses import dataclass

from fastapi import status
from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session

from app.api.errors import ApiError
from app.api.pagination import CursorPayload, encode_cursor
from app.api.schemas.staff import StaffUpdateRequest
from app.db.enums import UserRole, UserStatus
from app.db.models import User
from app.services.audit import AuditService
from app.services.session_security import revoke_user_sessions

ADMINISTRATOR_ROLES = (UserRole.OWNER, UserRole.ADMIN)


@dataclass(slots=True)
class StaffPage:
    items: list[User]
    next_cursor: str | None
    has_more: bool


class StaffService:
    def __init__(self, *, session: Session) -> None:
        self.session = session

    def list_staff(
        self,
        *,
        organization_id: uuid.UUID,
        limit: int,
        cursor: CursorPayload | None,
    ) -> StaffPage:
        query = select(User).where(
            User.organization_id == organization_id,
            User.deleted_at.is_(None),
        )
        if cursor is not None:
            query = query.where(
                or_(
                    User.created_at < cursor.created_at,
                    and_(User.created_at == cursor.created_at, User.id < cursor.id),
                )
            )
        query = query.order_by(User.created_at.desc(), User.id.desc()).limit(limit + 1)
        rows = list(self.session.scalars(query))
        has_more = len(rows) > limit
        items = rows[:limit]
        next_cursor = None
        if has_more and items:
            last = items[-1]
            next_cursor = encode_cursor(created_at=last.created_at, item_id=last.id)
        return StaffPage(items=items, next_cursor=next_cursor, has_more=has_more)

    def get_staff(self, *, organization_id: uuid.UUID, user_id: uuid.UUID) -> User:
        user = self.session.scalar(
            select(User).where(
                User.id == user_id,
                User.organization_id == organization_id,
                User.deleted_at.is_(None),
            )
        )
        if user is None:
            raise ApiError(
                status_code=status.HTTP_404_NOT_FOUND,
                code="STAFF_NOT_FOUND",
                message="Staff member was not found.",
            )
        return user

    def update_staff(
        self,
        *,
        organization_id: uuid.UUID,
        actor_user_id: uuid.UUID,
        user_id: uuid.UUID,
        payload: StaffUpdateRequest,
        ip_address: str | None,
    ) -> User:
        user = self.get_staff(organization_id=organization_id, user_id=user_id)
        changes = payload.model_dump(exclude_unset=True)
        previous_role = user.role
        requested_role = changes.get("role")
        if requested_role is not None:
            new_role = UserRole(requested_role.value)
            if previous_role in ADMINISTRATOR_ROLES and new_role not in ADMINISTRATOR_ROLES:
                self._ensure_not_final_active_administrator(organization_id, user.id)
            changes["role"] = new_role

        for field_name, value in changes.items():
            setattr(user, field_name, value)

        metadata: dict[str, object] = {"fields": sorted(changes)}
        if user.role != previous_role:
            metadata["previous_role"] = previous_role.value
            metadata["role"] = user.role.value
        AuditService.record(
            self.session,
            organization_id=organization_id,
            user_id=actor_user_id,
            action="staff_updated",
            entity_type="user",
            entity_id=user.id,
            actor_type="user",
            ip_address=ip_address,
            metadata=metadata,
        )
        self.session.commit()
        return user

    def deactivate_staff(
        self,
        *,
        organization_id: uuid.UUID,
        actor_user_id: uuid.UUID,
        user_id: uuid.UUID,
        ip_address: str | None,
    ) -> User:
        if actor_user_id == user_id:
            raise ApiError(
                status_code=status.HTTP_409_CONFLICT,
                code="SELF_DEACTIVATION_NOT_ALLOWED",
                message="You cannot deactivate your own account.",
            )
        user = self.get_staff(organization_id=organization_id, user_id=user_id)
        if user.status == UserStatus.DISABLED:
            return user
        if user.role in ADMINISTRATOR_ROLES and user.status == UserStatus.ACTIVE:
            self._ensure_not_final_active_administrator(organization_id, user.id)
        revoke_user_sessions(self.session, user)
        user.status = UserStatus.DISABLED
        AuditService.record(
            self.session,
            organization_id=organization_id,
            user_id=actor_user_id,
            action="staff_deactivated",
            entity_type="user",
            entity_id=user.id,
            actor_type="user",
            ip_address=ip_address,
            metadata={"role": user.role.value},
        )
        self.session.commit()
        return user

    def reactivate_staff(
        self,
        *,
        organization_id: uuid.UUID,
        actor_user_id: uuid.UUID,
        user_id: uuid.UUID,
        ip_address: str | None,
    ) -> User:
        user = self.get_staff(organization_id=organization_id, user_id=user_id)
        if user.status == UserStatus.ACTIVE:
            return user
        if user.status == UserStatus.INVITED:
            raise ApiError(
                status_code=status.HTTP_409_CONFLICT,
                code="INVITATION_ACCEPTANCE_REQUIRED",
                message="The staff invitation must be accepted before activation.",
            )
        user.status = UserStatus.ACTIVE
        AuditService.record(
            self.session,
            organization_id=organization_id,
            user_id=actor_user_id,
            action="staff_reactivated",
            entity_type="user",
            entity_id=user.id,
            actor_type="user",
            ip_address=ip_address,
            metadata={"role": user.role.value},
        )
        self.session.commit()
        return user

    def _ensure_not_final_active_administrator(
        self, organization_id: uuid.UUID, target_user_id: uuid.UUID
    ) -> None:
        active_administrators = list(
            self.session.scalars(
                select(User)
                .where(
                    User.organization_id == organization_id,
                    User.deleted_at.is_(None),
                    User.status == UserStatus.ACTIVE,
                    User.role.in_(ADMINISTRATOR_ROLES),
                )
                .with_for_update()
            )
        )
        if len(active_administrators) <= 1 and any(
            administrator.id == target_user_id for administrator in active_administrators
        ):
            raise ApiError(
                status_code=status.HTTP_409_CONFLICT,
                code="FINAL_ADMINISTRATOR_REQUIRED",
                message="The organization must retain at least one active administrator.",
            )
