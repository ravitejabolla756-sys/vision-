from __future__ import annotations

import uuid
from datetime import datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    field_serializer,
    field_validator,
    model_validator,
)

from app.api.schemas.common import StrictRequestModel, utc_isoformat


class OrganizationUpdateRequest(StrictRequestModel):
    name: str | None = Field(default=None, min_length=2, max_length=255)
    phone: str | None = Field(default=None, max_length=32)
    address: str | None = Field(default=None, max_length=500)
    city: str | None = Field(default=None, max_length=120)
    state: str | None = Field(default=None, max_length=120)
    country: str | None = Field(default=None, min_length=2, max_length=2)
    timezone: str | None = Field(default=None, min_length=1, max_length=64)
    language: str | None = Field(default=None, pattern=r"^[a-z]{2}(?:-[A-Z]{2})?$")

    @model_validator(mode="after")
    def validate_changes(self) -> OrganizationUpdateRequest:
        if not self.model_fields_set:
            raise ValueError("at least one organization field must be provided")
        required_fields = {"name", "country", "timezone", "language"}
        if any(
            getattr(self, field_name) is None
            for field_name in required_fields & self.model_fields_set
        ):
            raise ValueError("required organization fields cannot be null")
        return self

    @field_validator("country")
    @classmethod
    def normalize_country(cls, value: str | None) -> str | None:
        return value.upper() if value is not None else None

    @field_validator("timezone")
    @classmethod
    def validate_timezone(cls, value: str | None) -> str | None:
        if value is None:
            return None
        try:
            ZoneInfo(value)
        except ZoneInfoNotFoundError as exc:
            raise ValueError("timezone must be a valid IANA timezone") from exc
        return value


class OrganizationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    slug: str
    email: EmailStr
    phone: str | None
    address: str | None
    city: str | None
    state: str | None
    country: str
    timezone: str
    language: str
    created_at: datetime
    updated_at: datetime

    @field_serializer("created_at", "updated_at", when_used="json")
    def serialize_timestamp(self, value: datetime) -> str:
        serialized = utc_isoformat(value)
        if serialized is None:
            raise ValueError("timestamp is required")
        return serialized
