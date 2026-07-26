from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import NoReturn, Protocol, cast

from fastapi import status
from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session

from app.api.errors import ApiError
from app.api.pagination import CursorPayload, encode_cursor
from app.api.schemas.edge import (
    DeviceOperationalStatus,
    EdgeDeviceResponse,
    EdgeHeartbeatRequest,
    EdgePairRequest,
    PairingCodeResponse,
)
from app.core.config import Settings
from app.core.security import generate_opaque_secret, hash_secret, verify_secret
from app.db.enums import DeviceStatus, PairingStatus
from app.db.models import EdgeDevice, EdgeHeartbeatSample, EdgePairingCode
from app.services.audit import AuditService


def utc_now() -> datetime:
    return datetime.now(UTC)


def ensure_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


@dataclass(slots=True)
class PairingCodeCreated:
    pairing_code: EdgePairingCode
    raw_code: str


@dataclass(slots=True)
class DeviceCredentialIssued:
    device: EdgeDevice
    raw_credential: str


class CreatedResource(Protocol):
    id: uuid.UUID
    created_at: datetime


@dataclass(slots=True)
class Page[T]:
    items: list[T]
    next_cursor: str | None
    has_more: bool


class EdgeDeviceService:
    def __init__(self, *, session: Session, settings: Settings) -> None:
        self.session = session
        self.settings = settings

    def create_pairing_code(
        self,
        *,
        organization_id: uuid.UUID,
        actor_user_id: uuid.UUID,
        ip_address: str | None,
    ) -> PairingCodeCreated:
        code_id = uuid.uuid4()
        secret = generate_opaque_secret(32)
        raw_code = f"{code_id}.{secret}"
        pairing_code = EdgePairingCode(
            id=code_id,
            organization_id=organization_id,
            code_hash=hash_secret(secret),
            created_by_user_id=actor_user_id,
            expires_at=utc_now() + timedelta(minutes=self.settings.edge_pairing_code_ttl_minutes),
        )
        self.session.add(pairing_code)
        AuditService.record(
            self.session,
            organization_id=organization_id,
            user_id=actor_user_id,
            actor_type="user",
            action="edge_pairing_code_created",
            entity_type="edge_pairing_code",
            entity_id=pairing_code.id,
            ip_address=ip_address,
            metadata={"expires_at": pairing_code.expires_at.isoformat()},
        )
        self.session.commit()
        return PairingCodeCreated(pairing_code=pairing_code, raw_code=raw_code)

    def list_pairing_codes(
        self,
        *,
        organization_id: uuid.UUID,
        limit: int,
        cursor: CursorPayload | None,
    ) -> Page[EdgePairingCode]:
        query = select(EdgePairingCode).where(EdgePairingCode.organization_id == organization_id)
        if cursor is not None:
            query = query.where(
                or_(
                    EdgePairingCode.created_at < cursor.created_at,
                    and_(
                        EdgePairingCode.created_at == cursor.created_at,
                        EdgePairingCode.id < cursor.id,
                    ),
                )
            )
        rows = list(
            self.session.scalars(
                query.order_by(EdgePairingCode.created_at.desc(), EdgePairingCode.id.desc()).limit(
                    limit + 1
                )
            )
        )
        return self._page(rows, limit)

    def revoke_pairing_code(
        self,
        *,
        organization_id: uuid.UUID,
        actor_user_id: uuid.UUID,
        pairing_code_id: uuid.UUID,
        ip_address: str | None,
    ) -> EdgePairingCode:
        pairing_code = self._get_pairing_code(organization_id, pairing_code_id, lock=True)
        if pairing_code.used_at is not None:
            raise ApiError(
                status_code=status.HTTP_409_CONFLICT,
                code="PAIRING_CODE_ALREADY_USED",
                message="The pairing code has already been used.",
            )
        if pairing_code.revoked_at is None:
            pairing_code.revoked_at = utc_now()
            AuditService.record(
                self.session,
                organization_id=organization_id,
                user_id=actor_user_id,
                actor_type="user",
                action="edge_pairing_code_revoked",
                entity_type="edge_pairing_code",
                entity_id=pairing_code.id,
                ip_address=ip_address,
            )
            self.session.commit()
        return pairing_code

    def pair_device(
        self,
        *,
        payload: EdgePairRequest,
        ip_address: str | None,
    ) -> DeviceCredentialIssued:
        code_id, secret = self._parse_token(payload.pairing_code, "PAIRING_CODE_INVALID")
        pairing_code = self.session.scalar(
            select(EdgePairingCode).where(EdgePairingCode.id == code_id).with_for_update()
        )
        if pairing_code is None or not verify_secret(secret, pairing_code.code_hash):
            self._invalid_pairing_code()

        now = utc_now()
        if pairing_code.revoked_at is not None:
            raise ApiError(
                status_code=status.HTTP_400_BAD_REQUEST,
                code="PAIRING_CODE_REVOKED",
                message="The pairing code is not valid.",
            )
        if pairing_code.used_at is not None:
            raise ApiError(
                status_code=status.HTTP_409_CONFLICT,
                code="PAIRING_CODE_ALREADY_USED",
                message="The pairing code has already been used.",
            )
        if ensure_utc(pairing_code.expires_at) <= now:
            raise ApiError(
                status_code=status.HTTP_400_BAD_REQUEST,
                code="PAIRING_CODE_EXPIRED",
                message="The pairing code has expired.",
            )

        device_id = uuid.uuid4()
        credential_secret = generate_opaque_secret(32)
        raw_credential = f"{device_id}.{credential_secret}"
        device = EdgeDevice(
            id=device_id,
            organization_id=pairing_code.organization_id,
            name=payload.display_name,
            device_identifier=f"edge-{device_id.hex}",
            pairing_status=PairingStatus.PAIRED,
            credential_hash=hash_secret(credential_secret),
            credential_version=1,
            software_version=payload.agent_version,
            platform=payload.platform,
            hostname=payload.hostname,
            status=DeviceStatus.OFFLINE,
            last_ip_address=ip_address,
            paired_at=now,
            paired_by_user_id=pairing_code.created_by_user_id,
        )
        pairing_code.used_at = now
        self.session.add(device)
        AuditService.record(
            self.session,
            organization_id=device.organization_id,
            actor_type="edge_device",
            action="edge_device_paired",
            entity_type="edge_device",
            entity_id=device.id,
            ip_address=ip_address,
            metadata={"pairing_code_id": str(pairing_code.id)},
        )
        self.session.commit()
        return DeviceCredentialIssued(device=device, raw_credential=raw_credential)

    def list_devices(
        self,
        *,
        organization_id: uuid.UUID,
        limit: int,
        cursor: CursorPayload | None,
    ) -> Page[EdgeDevice]:
        query = select(EdgeDevice).where(
            EdgeDevice.organization_id == organization_id,
            EdgeDevice.deleted_at.is_(None),
        )
        if cursor is not None:
            query = query.where(
                or_(
                    EdgeDevice.created_at < cursor.created_at,
                    and_(EdgeDevice.created_at == cursor.created_at, EdgeDevice.id < cursor.id),
                )
            )
        rows = list(
            self.session.scalars(
                query.order_by(EdgeDevice.created_at.desc(), EdgeDevice.id.desc()).limit(limit + 1)
            )
        )
        return self._page(rows, limit)

    def get_device(self, *, organization_id: uuid.UUID, device_id: uuid.UUID) -> EdgeDevice:
        device = self.session.scalar(
            select(EdgeDevice).where(
                EdgeDevice.id == device_id,
                EdgeDevice.organization_id == organization_id,
                EdgeDevice.deleted_at.is_(None),
            )
        )
        if device is None:
            raise ApiError(
                status_code=status.HTTP_404_NOT_FOUND,
                code="EDGE_DEVICE_NOT_FOUND",
                message="Edge device was not found.",
            )
        return device

    def update_device(
        self,
        *,
        organization_id: uuid.UUID,
        actor_user_id: uuid.UUID,
        device_id: uuid.UUID,
        display_name: str,
        ip_address: str | None,
    ) -> EdgeDevice:
        device = self.get_device(organization_id=organization_id, device_id=device_id)
        device.name = display_name
        AuditService.record(
            self.session,
            organization_id=organization_id,
            user_id=actor_user_id,
            actor_type="user",
            action="edge_device_updated",
            entity_type="edge_device",
            entity_id=device.id,
            ip_address=ip_address,
            metadata={"fields": ["display_name"]},
        )
        self.session.commit()
        return device

    def rotate_credential(
        self,
        *,
        organization_id: uuid.UUID,
        actor_user_id: uuid.UUID,
        device_id: uuid.UUID,
        ip_address: str | None,
    ) -> DeviceCredentialIssued:
        device = self.get_device(organization_id=organization_id, device_id=device_id)
        if device.revoked_at is not None:
            raise ApiError(
                status_code=status.HTTP_409_CONFLICT,
                code="EDGE_DEVICE_REVOKED",
                message="A revoked device cannot rotate credentials.",
            )
        secret = generate_opaque_secret(32)
        device.credential_hash = hash_secret(secret)
        device.credential_version += 1
        AuditService.record(
            self.session,
            organization_id=organization_id,
            user_id=actor_user_id,
            actor_type="user",
            action="edge_device_credential_rotated",
            entity_type="edge_device",
            entity_id=device.id,
            ip_address=ip_address,
            metadata={"credential_version": device.credential_version},
        )
        self.session.commit()
        return DeviceCredentialIssued(
            device=device,
            raw_credential=f"{device.id}.{secret}",
        )

    def revoke_device(
        self,
        *,
        organization_id: uuid.UUID,
        actor_user_id: uuid.UUID,
        device_id: uuid.UUID,
        ip_address: str | None,
    ) -> EdgeDevice:
        device = self.get_device(organization_id=organization_id, device_id=device_id)
        if device.revoked_at is None:
            device.revoked_at = utc_now()
            device.pairing_status = PairingStatus.REVOKED
            device.status = DeviceStatus.DISABLED
            device.credential_hash = None
            device.credential_version += 1
            AuditService.record(
                self.session,
                organization_id=organization_id,
                user_id=actor_user_id,
                actor_type="user",
                action="edge_device_revoked",
                entity_type="edge_device",
                entity_id=device.id,
                ip_address=ip_address,
            )
            self.session.commit()
        return device

    def heartbeat(
        self,
        *,
        device: EdgeDevice,
        payload: EdgeHeartbeatRequest,
        ip_address: str | None,
    ) -> datetime:
        acknowledged_at = utc_now()
        device.last_heartbeat_at = acknowledged_at
        device.last_ip_address = ip_address
        device.software_version = payload.agent_version
        device.platform = payload.platform
        device.hostname = payload.hostname
        device.uptime_seconds = payload.uptime_seconds
        device.queue_depth = payload.queue_depth
        device.health_status = payload.health_status
        device.status = (
            DeviceStatus.DEGRADED if payload.health_status == "degraded" else DeviceStatus.ONLINE
        )
        self.session.add(
            EdgeHeartbeatSample(
                organization_id=device.organization_id,
                edge_device_id=device.id,
                received_at=acknowledged_at,
                uptime_seconds=payload.uptime_seconds,
                queue_depth=payload.queue_depth,
                health_status=payload.health_status,
            )
        )
        self.session.commit()
        return acknowledged_at

    def operational_status(
        self, device: EdgeDevice, *, now: datetime | None = None
    ) -> DeviceOperationalStatus:
        if device.revoked_at is not None or device.pairing_status == PairingStatus.REVOKED:
            return "revoked"
        if device.pairing_status != PairingStatus.PAIRED or device.credential_hash is None:
            return "unpaired"
        if device.last_heartbeat_at is None:
            return "offline"
        current = now or utc_now()
        heartbeat_at = ensure_utc(device.last_heartbeat_at)
        if (current - heartbeat_at).total_seconds() > self.settings.edge_offline_threshold_seconds:
            return "offline"
        if device.status == DeviceStatus.DEGRADED or device.health_status == "degraded":
            return "degraded"
        return "online"

    def device_response(self, device: EdgeDevice) -> EdgeDeviceResponse:
        return EdgeDeviceResponse(
            id=device.id,
            display_name=device.name,
            device_identifier=device.device_identifier,
            pairing_status=device.pairing_status.value,
            status=self.operational_status(device),
            credential_version=device.credential_version,
            agent_version=device.software_version,
            platform=device.platform,
            hostname=device.hostname,
            last_heartbeat_at=device.last_heartbeat_at,
            last_ip_address=device.last_ip_address,
            uptime_seconds=device.uptime_seconds,
            queue_depth=device.queue_depth,
            health_status=device.health_status,
            paired_at=device.paired_at,
            revoked_at=device.revoked_at,
            created_at=device.created_at,
            updated_at=device.updated_at,
        )

    @staticmethod
    def pairing_code_response(pairing_code: EdgePairingCode) -> PairingCodeResponse:
        now = utc_now()
        if pairing_code.revoked_at is not None:
            code_status = "revoked"
        elif pairing_code.used_at is not None:
            code_status = "used"
        elif ensure_utc(pairing_code.expires_at) <= now:
            code_status = "expired"
        else:
            code_status = "active"
        return PairingCodeResponse(
            id=pairing_code.id,
            status=code_status,
            expires_at=pairing_code.expires_at,
            used_at=pairing_code.used_at,
            revoked_at=pairing_code.revoked_at,
            created_at=pairing_code.created_at,
        )

    def _get_pairing_code(
        self, organization_id: uuid.UUID, pairing_code_id: uuid.UUID, *, lock: bool
    ) -> EdgePairingCode:
        query = select(EdgePairingCode).where(
            EdgePairingCode.id == pairing_code_id,
            EdgePairingCode.organization_id == organization_id,
        )
        pairing_code = self.session.scalar(query.with_for_update() if lock else query)
        if pairing_code is None:
            raise ApiError(
                status_code=status.HTTP_404_NOT_FOUND,
                code="PAIRING_CODE_NOT_FOUND",
                message="Pairing code was not found.",
            )
        return pairing_code

    @staticmethod
    def _parse_token(value: str, code: str) -> tuple[uuid.UUID, str]:
        try:
            raw_id, secret = value.split(".", maxsplit=1)
            token_id = uuid.UUID(raw_id)
        except (ValueError, AttributeError) as exc:
            raise ApiError(
                status_code=status.HTTP_400_BAD_REQUEST,
                code=code,
                message="The pairing code is not valid.",
            ) from exc
        if not secret:
            raise ApiError(
                status_code=status.HTTP_400_BAD_REQUEST,
                code=code,
                message="The pairing code is not valid.",
            )
        return token_id, secret

    @staticmethod
    def _invalid_pairing_code() -> NoReturn:
        raise ApiError(
            status_code=status.HTTP_400_BAD_REQUEST,
            code="PAIRING_CODE_INVALID",
            message="The pairing code is not valid.",
        )

    @staticmethod
    def _page[T](rows: list[T], limit: int) -> Page[T]:
        has_more = len(rows) > limit
        items = rows[:limit]
        next_cursor = None
        if has_more and items:
            last = cast(CreatedResource, items[-1])
            next_cursor = encode_cursor(created_at=last.created_at, item_id=last.id)
        return Page(items=items, next_cursor=next_cursor, has_more=has_more)
