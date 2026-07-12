from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Literal, NoReturn
from urllib.parse import urlencode

from fastapi import status
from sqlalchemy import and_, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.errors import ApiError
from app.api.pagination import CursorPayload, encode_cursor
from app.api.schemas.staff import (
    InvitationAcceptRequest,
    InvitationCreateRequest,
    InvitationResponse,
    StaffRole,
)
from app.core.config import Settings
from app.core.security import generate_opaque_secret, hash_secret, verify_secret
from app.db.enums import UserRole, UserStatus
from app.db.models import StaffInvitation, User
from app.services.audit import AuditService
from app.services.session_security import revoke_user_sessions

MANAGEABLE_ROLES = (UserRole.ADMIN, UserRole.OPERATOR, UserRole.VIEWER)


def utc_now() -> datetime:
    return datetime.now(UTC)


def ensure_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


@dataclass(slots=True)
class InvitationPage:
    items: list[StaffInvitation]
    next_cursor: str | None
    has_more: bool


@dataclass(slots=True)
class CreatedInvitation:
    invitation: StaffInvitation
    invitation_url: str | None


@dataclass(slots=True)
class AcceptedInvitation:
    user: User
    created: bool


class InvitationService:
    def __init__(self, *, session: Session, settings: Settings) -> None:
        self.session = session
        self.settings = settings

    def create_invitation(
        self,
        *,
        organization_id: uuid.UUID,
        actor_user_id: uuid.UUID,
        payload: InvitationCreateRequest,
        ip_address: str | None,
    ) -> CreatedInvitation:
        now = utc_now()
        email = str(payload.email).lower()
        existing_user = self.session.scalar(
            select(User).where(
                User.organization_id == organization_id,
                func.lower(User.email) == email,
                User.deleted_at.is_(None),
            )
        )
        if existing_user is not None and existing_user.status == UserStatus.ACTIVE:
            raise ApiError(
                status_code=status.HTTP_409_CONFLICT,
                code="STAFF_ALREADY_ACTIVE",
                message="An active staff member already uses this email address.",
            )

        pending_invitation = self.session.scalar(
            select(StaffInvitation)
            .where(
                StaffInvitation.organization_id == organization_id,
                StaffInvitation.email == email,
                StaffInvitation.accepted_at.is_(None),
                StaffInvitation.revoked_at.is_(None),
            )
            .with_for_update()
        )
        if pending_invitation is not None:
            if ensure_utc(pending_invitation.expires_at) > now:
                raise ApiError(
                    status_code=status.HTTP_409_CONFLICT,
                    code="INVITATION_ALREADY_PENDING",
                    message="A pending invitation already exists for this email address.",
                )
            pending_invitation.revoked_at = now
            self.session.flush()

        secret = generate_opaque_secret()
        invitation = StaffInvitation(
            organization_id=organization_id,
            email=email,
            role=UserRole(payload.role.value),
            token_hash=hash_secret(secret),
            expires_at=now + timedelta(hours=self.settings.invitation_ttl_hours),
            invited_by_user_id=actor_user_id,
        )
        self.session.add(invitation)
        try:
            self.session.flush()
            AuditService.record(
                self.session,
                organization_id=organization_id,
                user_id=actor_user_id,
                action="staff_invitation_created",
                entity_type="staff_invitation",
                entity_id=invitation.id,
                actor_type="user",
                ip_address=ip_address,
                metadata={"role": invitation.role.value},
            )
            self.session.commit()
        except IntegrityError as exc:
            self.session.rollback()
            raise ApiError(
                status_code=status.HTTP_409_CONFLICT,
                code="INVITATION_CONFLICT",
                message="A pending invitation already exists for this email address.",
            ) from exc

        invitation_url = None
        if self.settings.environment.lower() in {"development", "test"}:
            raw_token = f"{invitation.id}.{secret}"
            query = urlencode({"invitation_token": raw_token})
            invitation_url = f"{self.settings.frontend_app_url.rstrip('/')}/signup?{query}"
        return CreatedInvitation(invitation=invitation, invitation_url=invitation_url)

    def list_invitations(
        self,
        *,
        organization_id: uuid.UUID,
        limit: int,
        cursor: CursorPayload | None,
    ) -> InvitationPage:
        query = select(StaffInvitation).where(StaffInvitation.organization_id == organization_id)
        if cursor is not None:
            query = query.where(
                or_(
                    StaffInvitation.created_at < cursor.created_at,
                    and_(
                        StaffInvitation.created_at == cursor.created_at,
                        StaffInvitation.id < cursor.id,
                    ),
                )
            )
        query = query.order_by(StaffInvitation.created_at.desc(), StaffInvitation.id.desc()).limit(
            limit + 1
        )
        rows = list(self.session.scalars(query))
        has_more = len(rows) > limit
        items = rows[:limit]
        next_cursor = None
        if has_more and items:
            last = items[-1]
            next_cursor = encode_cursor(created_at=last.created_at, item_id=last.id)
        return InvitationPage(items=items, next_cursor=next_cursor, has_more=has_more)

    def revoke_invitation(
        self,
        *,
        organization_id: uuid.UUID,
        actor_user_id: uuid.UUID,
        invitation_id: uuid.UUID,
        ip_address: str | None,
    ) -> StaffInvitation:
        invitation = self.session.scalar(
            select(StaffInvitation)
            .where(
                StaffInvitation.id == invitation_id,
                StaffInvitation.organization_id == organization_id,
            )
            .with_for_update()
        )
        if invitation is None:
            raise ApiError(
                status_code=status.HTTP_404_NOT_FOUND,
                code="INVITATION_NOT_FOUND",
                message="Invitation was not found.",
            )
        if invitation.accepted_at is not None:
            raise ApiError(
                status_code=status.HTTP_409_CONFLICT,
                code="INVITATION_ALREADY_ACCEPTED",
                message="Accepted invitations cannot be revoked.",
            )
        if invitation.revoked_at is not None:
            return invitation
        invitation.revoked_at = utc_now()
        AuditService.record(
            self.session,
            organization_id=organization_id,
            user_id=actor_user_id,
            action="staff_invitation_revoked",
            entity_type="staff_invitation",
            entity_id=invitation.id,
            actor_type="user",
            ip_address=ip_address,
            metadata={"role": invitation.role.value},
        )
        self.session.commit()
        return invitation

    def accept_invitation(
        self,
        *,
        payload: InvitationAcceptRequest,
        ip_address: str | None,
    ) -> AcceptedInvitation:
        invitation = self._resolve_verified_invitation(payload.token)
        now = utc_now()
        if invitation.accepted_at is not None:
            raise ApiError(
                status_code=status.HTTP_409_CONFLICT,
                code="INVITATION_ALREADY_ACCEPTED",
                message="This invitation has already been accepted.",
            )
        if invitation.revoked_at is not None:
            raise ApiError(
                status_code=status.HTTP_409_CONFLICT,
                code="INVITATION_REVOKED",
                message="This invitation has been revoked.",
            )
        if ensure_utc(invitation.expires_at) <= now:
            raise ApiError(
                status_code=status.HTTP_409_CONFLICT,
                code="INVITATION_EXPIRED",
                message="This invitation has expired.",
            )
        if invitation.role not in MANAGEABLE_ROLES:
            raise ApiError(
                status_code=status.HTTP_409_CONFLICT,
                code="INVITATION_ROLE_INVALID",
                message="This invitation contains an invalid staff role.",
            )

        user = self.session.scalar(
            select(User)
            .where(
                User.organization_id == invitation.organization_id,
                func.lower(User.email) == invitation.email,
                User.deleted_at.is_(None),
            )
            .with_for_update()
        )
        if user is not None and user.status == UserStatus.ACTIVE:
            raise ApiError(
                status_code=status.HTTP_409_CONFLICT,
                code="STAFF_ALREADY_ACTIVE",
                message="An active staff account already exists for this invitation.",
            )

        created = user is None
        if user is None:
            user = User(
                organization_id=invitation.organization_id,
                email=invitation.email,
                password_hash=hash_secret(payload.password),
                first_name=payload.first_name,
                last_name=payload.last_name,
                phone=payload.phone,
                role=invitation.role,
                status=UserStatus.ACTIVE,
                email_verified_at=now,
            )
            self.session.add(user)
        else:
            revoke_user_sessions(self.session, user)
            user.password_hash = hash_secret(payload.password)
            user.first_name = payload.first_name
            user.last_name = payload.last_name
            user.phone = payload.phone
            user.role = invitation.role
            user.status = UserStatus.ACTIVE
            user.email_verified_at = now

        invitation.accepted_at = now
        try:
            self.session.flush()
            AuditService.record(
                self.session,
                organization_id=invitation.organization_id,
                user_id=user.id,
                action="staff_invitation_accepted",
                entity_type="staff_invitation",
                entity_id=invitation.id,
                actor_type="user",
                ip_address=ip_address,
                metadata={"role": user.role.value},
            )
            self.session.commit()
        except IntegrityError as exc:
            self.session.rollback()
            raise ApiError(
                status_code=status.HTTP_409_CONFLICT,
                code="INVITATION_ACCEPTANCE_CONFLICT",
                message="The invitation could not be accepted.",
            ) from exc
        return AcceptedInvitation(user=user, created=created)

    def invitation_response(
        self, invitation: StaffInvitation, *, invitation_url: str | None = None
    ) -> InvitationResponse:
        return InvitationResponse(
            id=invitation.id,
            organization_id=invitation.organization_id,
            email=invitation.email,
            role=StaffRole(invitation.role.value),
            status=self._invitation_status(invitation),
            expires_at=invitation.expires_at,
            accepted_at=invitation.accepted_at,
            revoked_at=invitation.revoked_at,
            invited_by_user_id=invitation.invited_by_user_id,
            created_at=invitation.created_at,
            updated_at=invitation.updated_at,
            invitation_url=invitation_url,
        )

    def _resolve_verified_invitation(self, raw_token: str) -> StaffInvitation:
        invitation_id_raw, separator, secret = raw_token.partition(".")
        if separator == "" or not secret:
            self._raise_invalid_token()
        try:
            invitation_id = uuid.UUID(invitation_id_raw)
        except ValueError:
            self._raise_invalid_token()

        invitation = self.session.scalar(
            select(StaffInvitation).where(StaffInvitation.id == invitation_id).with_for_update()
        )
        if invitation is None or not verify_secret(secret, invitation.token_hash):
            self._raise_invalid_token()
        return invitation

    @staticmethod
    def _invitation_status(
        invitation: StaffInvitation,
    ) -> Literal["pending", "expired", "accepted", "revoked"]:
        if invitation.accepted_at is not None:
            return "accepted"
        if invitation.revoked_at is not None:
            return "revoked"
        if ensure_utc(invitation.expires_at) <= utc_now():
            return "expired"
        return "pending"

    @staticmethod
    def _raise_invalid_token() -> NoReturn:
        raise ApiError(
            status_code=status.HTTP_400_BAD_REQUEST,
            code="INVITATION_INVALID",
            message="The invitation token is invalid.",
        )
