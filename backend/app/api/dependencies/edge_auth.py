from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Annotated, NoReturn

from fastapi import Depends, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.errors import ApiError
from app.core.security import verify_secret
from app.db.enums import PairingStatus
from app.db.models import EdgeDevice
from app.db.session import get_db_session

edge_bearer = HTTPBearer(auto_error=False, scheme_name="EdgeDeviceCredential")


@dataclass(slots=True)
class EdgeAuthContext:
    device: EdgeDevice
    organization_id: uuid.UUID


def get_current_edge_device(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(edge_bearer)],
    session: Annotated[Session, Depends(get_db_session)],
) -> EdgeAuthContext:
    if credentials is None or credentials.scheme.lower() != "bearer":
        _invalid_credential()
    try:
        raw_device_id, secret = credentials.credentials.split(".", maxsplit=1)
        device_id = uuid.UUID(raw_device_id)
    except (AttributeError, ValueError) as exc:
        raise _credential_error() from exc

    device = session.scalar(
        select(EdgeDevice).where(
            EdgeDevice.id == device_id,
            EdgeDevice.deleted_at.is_(None),
        )
    )
    if (
        device is None
        or device.revoked_at is not None
        or device.pairing_status != PairingStatus.PAIRED
        or device.credential_hash is None
        or not secret
        or not verify_secret(secret, device.credential_hash)
    ):
        _invalid_credential()
    return EdgeAuthContext(device=device, organization_id=device.organization_id)


def _credential_error() -> ApiError:
    return ApiError(
        status_code=status.HTTP_401_UNAUTHORIZED,
        code="EDGE_CREDENTIAL_INVALID",
        message="The Edge device credential is invalid.",
    )


def _invalid_credential() -> NoReturn:
    raise _credential_error()
