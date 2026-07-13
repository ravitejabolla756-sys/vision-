from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import Field, field_validator, model_validator

from app.api.schemas.common import StrictRequestModel
from app.api.schemas.event import SupportedEventType

SupportedNotificationChannel = Literal["in_app", "email"]
SupportedSeverity = Literal["low", "medium", "high", "critical"]
NotificationReadState = Literal["unread", "read"]
DeliveryStatus = Literal["queued", "processing", "sent", "delivered", "failed", "cancelled"]

SUPPORTED_NOTIFICATION_CHANNELS = {"in_app", "email"}


class AlertRuleBaseRequest(StrictRequestModel):
    name: str = Field(min_length=1, max_length=120)
    event_type: SupportedEventType
    minimum_severity: SupportedSeverity | None = None
    minimum_confidence: float | None = Field(default=None, ge=0, le=1)
    cooldown_seconds: int = Field(default=60, ge=0, le=86400)
    camera_ids: list[uuid.UUID] = Field(default_factory=list, max_length=100)
    zone_ids: list[uuid.UUID] = Field(default_factory=list, max_length=100)
    recipient_user_ids: list[uuid.UUID] = Field(min_length=1, max_length=100)
    channels: list[SupportedNotificationChannel] = Field(min_length=1, max_length=2)
    enabled: bool = True

    @field_validator("name")
    @classmethod
    def normalize_name(cls, value: str) -> str:
        return " ".join(value.strip().split())

    @field_validator("camera_ids", "zone_ids", "recipient_user_ids")
    @classmethod
    def reject_duplicate_ids(cls, value: list[uuid.UUID]) -> list[uuid.UUID]:
        if len(set(value)) != len(value):
            raise ValueError("duplicate identifiers are not allowed")
        return value

    @field_validator("channels")
    @classmethod
    def reject_duplicate_channels(
        cls, value: list[SupportedNotificationChannel]
    ) -> list[SupportedNotificationChannel]:
        if len(set(value)) != len(value):
            raise ValueError("duplicate channels are not allowed")
        return value

    @model_validator(mode="before")
    @classmethod
    def reject_server_owned_fields(cls, value: object) -> object:
        if isinstance(value, dict) and "organization_id" in value:
            raise ValueError("organization_id is server-derived")
        return value


class AlertRuleCreateRequest(AlertRuleBaseRequest):
    pass


class AlertRuleUpdateRequest(StrictRequestModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    minimum_severity: SupportedSeverity | None = None
    minimum_confidence: float | None = Field(default=None, ge=0, le=1)
    cooldown_seconds: int | None = Field(default=None, ge=0, le=86400)
    camera_ids: list[uuid.UUID] | None = Field(default=None, max_length=100)
    zone_ids: list[uuid.UUID] | None = Field(default=None, max_length=100)
    recipient_user_ids: list[uuid.UUID] | None = Field(default=None, min_length=1, max_length=100)
    channels: list[SupportedNotificationChannel] | None = Field(
        default=None, min_length=1, max_length=2
    )
    enabled: bool | None = None

    @field_validator("name")
    @classmethod
    def normalize_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return " ".join(value.strip().split())

    @field_validator("camera_ids", "zone_ids", "recipient_user_ids")
    @classmethod
    def reject_duplicate_optional_ids(cls, value: list[uuid.UUID] | None) -> list[uuid.UUID] | None:
        if value is not None and len(set(value)) != len(value):
            raise ValueError("duplicate identifiers are not allowed")
        return value

    @field_validator("channels")
    @classmethod
    def reject_duplicate_optional_channels(
        cls, value: list[SupportedNotificationChannel] | None
    ) -> list[SupportedNotificationChannel] | None:
        if value is not None and len(set(value)) != len(value):
            raise ValueError("duplicate channels are not allowed")
        return value


class AlertRuleResponse(StrictRequestModel):
    id: uuid.UUID
    name: str
    event_type: SupportedEventType
    minimum_severity: SupportedSeverity | None
    minimum_confidence: float | None
    cooldown_seconds: int
    enabled: bool
    camera_ids: list[uuid.UUID]
    zone_ids: list[uuid.UUID]
    recipient_user_ids: list[uuid.UUID]
    channels: list[SupportedNotificationChannel]
    created_by_user_id: uuid.UUID
    updated_by_user_id: uuid.UUID | None
    created_at: datetime
    updated_at: datetime
    deactivated_at: datetime | None


class EventSummaryResponse(StrictRequestModel):
    id: uuid.UUID
    event_type: SupportedEventType
    severity: SupportedSeverity
    camera_id: uuid.UUID
    camera_name: str | None
    zone_id: uuid.UUID | None
    occurred_at: datetime


class NotificationResponse(StrictRequestModel):
    id: uuid.UUID
    event_id: uuid.UUID
    alert_rule_id: uuid.UUID
    title: str
    body: str
    severity: SupportedSeverity
    status: NotificationReadState
    read_at: datetime | None
    created_at: datetime
    event: EventSummaryResponse


class UnreadCountResponse(StrictRequestModel):
    unread_count: int


class NotificationDeliveryResponse(StrictRequestModel):
    id: uuid.UUID
    notification_id: uuid.UUID
    event_id: uuid.UUID
    alert_rule_id: uuid.UUID
    recipient_user_id: uuid.UUID
    recipient_email_masked: str
    channel: SupportedNotificationChannel
    status: DeliveryStatus
    attempt_count: int
    provider_name: str | None
    provider_message_id: str | None
    provider_event_status: str | None
    last_error_code: str | None
    sent_at: datetime | None
    delivered_at: datetime | None
    failed_at: datetime | None
    created_at: datetime
