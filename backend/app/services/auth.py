from __future__ import annotations

import re
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from fastapi import Response, status
from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session, joinedload

from app.api.errors import ApiError
from app.api.schemas.auth import LoginRequest, RegisterRequest, UserSessionResponse
from app.core.config import Settings
from app.core.security import (
    create_access_token,
    decode_access_token,
    generate_opaque_secret,
    hash_secret,
    verify_secret,
)
from app.db.enums import UserRole, UserStatus
from app.db.models import Organization, RefreshToken, User
from app.services.audit import AuditService

SLUG_PATTERN = re.compile(r"[^a-z0-9]+")


@dataclass(slots=True)
class AuthenticatedUser:
    user: User
    organization: Organization


@dataclass(slots=True)
class SessionTokens:
    access_token: str
    refresh_token: str
    csrf_token: str


@dataclass(slots=True)
class SessionResult:
    payload: UserSessionResponse
    tokens: SessionTokens


def _slugify(value: str) -> str:
    normalized = value.strip().lower()
    normalized = SLUG_PATTERN.sub("-", normalized).strip("-")
    return normalized or "organization"


def _utc_now() -> datetime:
    return datetime.now(UTC)


def _ensure_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def _base_user_query() -> Select[tuple[User]]:
    return select(User).options(joinedload(User.organization)).where(User.deleted_at.is_(None))


class AuthService:
    def __init__(self, *, session: Session, settings: Settings) -> None:
        self.session = session
        self.settings = settings

    def register_owner(
        self,
        payload: RegisterRequest,
        *,
        ip_address: str | None,
        user_agent: str | None,
    ) -> SessionResult:
        slug = payload.organization_slug or _slugify(payload.organization_name)
        slug = self._unique_slug(slug)

        organization = Organization(
            name=payload.organization_name.strip(),
            slug=slug,
            email=str(payload.email).lower(),
            phone=payload.phone,
            city=payload.city,
            country="IN",
            timezone="UTC",
            plan="starter",
            subscription_status="trial",
            camera_limit=4,
        )
        self.session.add(organization)
        self.session.flush()

        user = User(
            organization_id=organization.id,
            email=str(payload.email).lower(),
            password_hash=hash_secret(payload.password),
            first_name=payload.first_name.strip(),
            last_name=payload.last_name.strip(),
            phone=payload.phone,
            role=UserRole.OWNER,
            status=UserStatus.ACTIVE,
            email_verified_at=_utc_now(),
        )
        self.session.add(user)
        self.session.flush()

        AuditService.record(
            self.session,
            organization_id=organization.id,
            user_id=user.id,
            action="auth_register_owner",
            entity_type="user",
            entity_id=user.id,
            actor_type="user",
            ip_address=ip_address,
            metadata={"role": user.role.value},
        )

        response_payload = self._build_session_response(
            user=user,
            organization=organization,
            ip_address=ip_address,
            user_agent=user_agent,
        )
        self.session.commit()
        return response_payload

    def login(
        self,
        payload: LoginRequest,
        *,
        ip_address: str | None,
        user_agent: str | None,
    ) -> SessionResult:
        user = self._find_login_user(payload.email, payload.organization_slug)
        if user is None or not verify_secret(payload.password, user.password_hash):
            if user is not None:
                organization_id = user.organization_id
            else:
                organization_id = None
            if organization_id is not None:
                AuditService.record(
                    self.session,
                    organization_id=organization_id,
                    user_id=user.id if user is not None else None,
                    action="auth_login_failed",
                    entity_type="user",
                    entity_id=user.id if user is not None else None,
                    actor_type="user",
                    ip_address=ip_address,
                    metadata={"email": payload.email},
                )
                self.session.commit()
            raise ApiError(
                status_code=status.HTTP_401_UNAUTHORIZED,
                code="INVALID_CREDENTIALS",
                message="Invalid email, organization, or password.",
            )

        if user.status != UserStatus.ACTIVE:
            raise ApiError(
                status_code=status.HTTP_403_FORBIDDEN,
                code="AUTH_FORBIDDEN",
                message="Your account is not active.",
            )

        user.last_login_at = _utc_now()
        AuditService.record(
            self.session,
            organization_id=user.organization_id,
            user_id=user.id,
            action="auth_login_succeeded",
            entity_type="user",
            entity_id=user.id,
            actor_type="user",
            ip_address=ip_address,
            metadata={"role": user.role.value},
        )
        response_payload = self._build_session_response(
            user=user,
            organization=user.organization,
            ip_address=ip_address,
            user_agent=user_agent,
        )
        self.session.commit()
        return response_payload

    def refresh(
        self,
        refresh_token: str,
        *,
        ip_address: str | None,
        user_agent: str | None,
    ) -> SessionResult:
        token_record, user = self._resolve_refresh_token(refresh_token)
        if (
            token_record.revoked_at is not None
            or _ensure_utc(token_record.expires_at) <= _utc_now()
        ):
            raise ApiError(
                status_code=status.HTTP_401_UNAUTHORIZED,
                code="SESSION_EXPIRED",
                message="Your session has expired.",
            )

        token_record.revoked_at = _utc_now()
        token_record.last_used_at = _utc_now()

        response_payload = self._build_session_response(
            user=user,
            organization=user.organization,
            ip_address=ip_address,
            user_agent=user_agent,
            token_family=token_record.token_family,
        )

        AuditService.record(
            self.session,
            organization_id=user.organization_id,
            user_id=user.id,
            action="auth_refresh",
            entity_type="refresh_token",
            entity_id=token_record.id,
            actor_type="user",
            ip_address=ip_address,
        )
        self.session.commit()
        return response_payload

    def logout(
        self,
        refresh_token: str | None,
        *,
        current_user: User | None,
        ip_address: str | None,
    ) -> None:
        user: User | None = None
        if refresh_token is not None:
            try:
                token_record, user = self._resolve_refresh_token(refresh_token)
            except ApiError:
                token_record = None
                user = current_user
            if token_record is not None and token_record.revoked_at is None:
                if user is None:
                    raise ApiError(
                        status_code=status.HTTP_401_UNAUTHORIZED,
                        code="AUTH_INVALID",
                        message="Authentication is required.",
                    )
                token_record.revoked_at = _utc_now()
                AuditService.record(
                    self.session,
                    organization_id=user.organization_id,
                    user_id=user.id,
                    action="auth_logout",
                    entity_type="refresh_token",
                    entity_id=token_record.id,
                    actor_type="user",
                    ip_address=ip_address,
                )
                self.session.commit()
                return

        if current_user is not None:
            AuditService.record(
                self.session,
                organization_id=current_user.organization_id,
                user_id=current_user.id,
                action="auth_logout",
                entity_type="user",
                entity_id=current_user.id,
                actor_type="user",
                ip_address=ip_address,
            )
            self.session.commit()

    def get_authenticated_user(self, access_token: str) -> AuthenticatedUser:
        try:
            payload = decode_access_token(access_token, self.settings.auth_secret_key)
        except Exception as exc:
            raise ApiError(
                status_code=status.HTTP_401_UNAUTHORIZED,
                code="AUTH_INVALID",
                message="Authentication is required.",
            ) from exc

        user_id = payload.get("sub")
        if not isinstance(user_id, str):
            raise ApiError(
                status_code=status.HTTP_401_UNAUTHORIZED,
                code="AUTH_INVALID",
                message="Authentication is required.",
            )

        user = self.session.scalar(
            _base_user_query().where(
                User.id == uuid.UUID(user_id),
                User.status == UserStatus.ACTIVE,
            )
        )
        if user is None:
            raise ApiError(
                status_code=status.HTTP_401_UNAUTHORIZED,
                code="AUTH_INVALID",
                message="Authentication is required.",
            )

        token_session_version = payload.get("session_version", 0)
        if type(token_session_version) is not int or token_session_version != user.session_version:
            raise ApiError(
                status_code=status.HTTP_401_UNAUTHORIZED,
                code="AUTH_INVALID",
                message="Authentication is required.",
            )

        return AuthenticatedUser(user=user, organization=user.organization)

    def apply_session_cookies(self, response: Response, session_result: SessionResult) -> None:
        response.set_cookie(
            key=self.settings.access_cookie_name,
            value=session_result.tokens.access_token,
            httponly=True,
            secure=self.settings.auth_cookie_secure,
            samesite=self.settings.auth_cookie_samesite,
            domain=self.settings.auth_cookie_domain,
            path=self.settings.auth_cookie_path,
            max_age=self.settings.access_token_ttl_minutes * 60,
        )
        response.set_cookie(
            key=self.settings.refresh_cookie_name,
            value=session_result.tokens.refresh_token,
            httponly=True,
            secure=self.settings.auth_cookie_secure,
            samesite=self.settings.auth_cookie_samesite,
            domain=self.settings.auth_cookie_domain,
            path=self.settings.auth_cookie_path,
            max_age=self.settings.refresh_token_ttl_days * 24 * 60 * 60,
        )
        response.set_cookie(
            key=self.settings.csrf_cookie_name,
            value=session_result.tokens.csrf_token,
            httponly=False,
            secure=self.settings.auth_cookie_secure,
            samesite=self.settings.auth_cookie_samesite,
            domain=self.settings.auth_cookie_domain,
            path=self.settings.auth_cookie_path,
            max_age=self.settings.refresh_token_ttl_days * 24 * 60 * 60,
        )

    def clear_session_cookies(self, response: Response) -> None:
        for cookie_name, httponly in (
            (self.settings.access_cookie_name, True),
            (self.settings.refresh_cookie_name, True),
            (self.settings.csrf_cookie_name, False),
        ):
            response.delete_cookie(
                key=cookie_name,
                httponly=httponly,
                secure=self.settings.auth_cookie_secure,
                samesite=self.settings.auth_cookie_samesite,
                domain=self.settings.auth_cookie_domain,
                path=self.settings.auth_cookie_path,
            )

    def _build_session_response(
        self,
        *,
        user: User,
        organization: Organization,
        ip_address: str | None,
        user_agent: str | None,
        token_family: uuid.UUID | None = None,
    ) -> SessionResult:
        now = _utc_now()
        access_token = create_access_token(
            secret_key=self.settings.auth_secret_key,
            subject=str(user.id),
            organization_id=str(organization.id),
            role=user.role.value,
            session_version=user.session_version,
            ttl_minutes=self.settings.access_token_ttl_minutes,
            now=now,
        )
        refresh_secret = generate_opaque_secret()
        refresh_record = RefreshToken(
            user_id=user.id,
            token_hash=hash_secret(refresh_secret),
            token_family=token_family or uuid.uuid4(),
            expires_at=now + timedelta(days=self.settings.refresh_token_ttl_days),
            created_at=now,
            last_used_at=now,
            ip_address=ip_address,
            user_agent=(user_agent or "")[:512] or None,
        )
        self.session.add(refresh_record)
        self.session.flush()

        csrf_token = generate_opaque_secret(24)
        refresh_token = f"{refresh_record.id}.{refresh_secret}"
        return SessionResult(
            payload=UserSessionResponse(
                user={
                    "id": str(user.id),
                    "organization_id": str(user.organization_id),
                    "email": user.email,
                    "first_name": user.first_name,
                    "last_name": user.last_name,
                    "role": user.role.value,
                    "status": user.status.value,
                    "organization": {
                        "id": str(organization.id),
                        "name": organization.name,
                        "slug": organization.slug,
                    },
                },
                csrf_token=csrf_token,
            ),
            tokens=SessionTokens(
                access_token=access_token,
                refresh_token=refresh_token,
                csrf_token=csrf_token,
            ),
        )

    def _find_login_user(self, email: str, organization_slug: str | None) -> User | None:
        query = _base_user_query().where(func.lower(User.email) == email.lower())
        if organization_slug is not None:
            query = query.join(User.organization).where(Organization.slug == organization_slug)
            return self.session.scalar(query)

        users = list(self.session.scalars(query))
        if len(users) > 1:
            raise ApiError(
                status_code=status.HTTP_409_CONFLICT,
                code="ORGANIZATION_CONTEXT_REQUIRED",
                message="Organization slug is required for this account.",
            )
        return users[0] if users else None

    def _resolve_refresh_token(self, refresh_token: str) -> tuple[RefreshToken, User]:
        token_id, secret = self._split_refresh_token(refresh_token)
        token_record = self.session.scalar(
            select(RefreshToken)
            .options(joinedload(RefreshToken.user).joinedload(User.organization))
            .where(RefreshToken.id == token_id)
        )
        if token_record is None or not verify_secret(secret, token_record.token_hash):
            raise ApiError(
                status_code=status.HTTP_401_UNAUTHORIZED,
                code="AUTH_INVALID",
                message="Authentication is required.",
            )
        user = token_record.user
        if user.deleted_at is not None or user.status != UserStatus.ACTIVE:
            raise ApiError(
                status_code=status.HTTP_401_UNAUTHORIZED,
                code="AUTH_INVALID",
                message="Authentication is required.",
            )
        return token_record, user

    @staticmethod
    def _split_refresh_token(refresh_token: str) -> tuple[uuid.UUID, str]:
        token_id_raw, separator, secret = refresh_token.partition(".")
        if separator == "" or not secret:
            raise ApiError(
                status_code=status.HTTP_401_UNAUTHORIZED,
                code="AUTH_INVALID",
                message="Authentication is required.",
            )
        try:
            token_id = uuid.UUID(token_id_raw)
        except ValueError as exc:
            raise ApiError(
                status_code=status.HTTP_401_UNAUTHORIZED,
                code="AUTH_INVALID",
                message="Authentication is required.",
            ) from exc
        return token_id, secret

    def _unique_slug(self, candidate: str) -> str:
        base_slug = _slugify(candidate)
        slug = base_slug
        counter = 2
        while (
            self.session.scalar(select(Organization.id).where(Organization.slug == slug))
            is not None
        ):
            slug = f"{base_slug}-{counter}"
            counter += 1
        return slug
