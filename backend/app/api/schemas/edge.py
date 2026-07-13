from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import ConfigDict, Field

from app.api.schemas.common import StrictRequestModel

DeviceOperationalStatus = Literal["unpaired", "online", "degraded", "offline", "revoked"]
DeviceHealthStatus = Literal["healthy", "degraded"]


class PairingCodeResponse(StrictRequestModel):
    id: uuid.UUID
    status: Literal["active", "used", "expired", "revoked"]
    expires_at: datetime
    used_at: datetime | None
    revoked_at: datetime | None
    created_at: datetime


class PairingCodeCreatedResponse(PairingCodeResponse):
    code: str


class EdgePairRequest(StrictRequestModel):
    pairing_code: str = Field(min_length=40, max_length=255)
    display_name: str = Field(min_length=1, max_length=255)
    agent_version: str | None = Field(default=None, max_length=50)
    platform: str | None = Field(default=None, max_length=100)
    hostname: str | None = Field(default=None, max_length=255)


class EdgeHeartbeatRequest(StrictRequestModel):
    agent_version: str | None = Field(default=None, max_length=50)
    platform: str | None = Field(default=None, max_length=100)
    hostname: str | None = Field(default=None, max_length=255)
    uptime_seconds: int | None = Field(default=None, ge=0)
    queue_depth: int | None = Field(default=None, ge=0)
    health_status: DeviceHealthStatus = "healthy"


class EdgeDeviceUpdateRequest(StrictRequestModel):
    display_name: str = Field(min_length=1, max_length=255)


class EdgeDeviceResponse(StrictRequestModel):
    model_config = ConfigDict(from_attributes=True, extra="forbid")

    id: uuid.UUID
    display_name: str
    device_identifier: str
    pairing_status: str
    status: DeviceOperationalStatus
    credential_version: int
    agent_version: str | None
    platform: str | None
    hostname: str | None
    last_heartbeat_at: datetime | None
    last_ip_address: str | None
    uptime_seconds: int | None
    queue_depth: int | None
    health_status: str | None
    paired_at: datetime | None
    revoked_at: datetime | None
    created_at: datetime
    updated_at: datetime


class EdgePairResponse(StrictRequestModel):
    device_id: uuid.UUID
    credential: str
    heartbeat_interval_seconds: int
    device: EdgeDeviceResponse


class EdgeCredentialRotationResponse(StrictRequestModel):
    device_id: uuid.UUID
    credential: str
    credential_version: int


class EdgeHeartbeatResponse(StrictRequestModel):
    acknowledged_at: datetime
    next_heartbeat_interval_seconds: int
    status: DeviceOperationalStatus
