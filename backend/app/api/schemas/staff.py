from __future__ import annotations

import uuid
from datetime import datetime
from enum import StrEnum
from typing import Literal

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
from app.api.schemas.validators import validate_password_strength
from app.db.enums import UserRole, UserStatus


class StaffRole(StrEnum):
    ADMIN = "admin"
    OPERATOR = "operator"
    VIEWER = "viewer"


class StaffUpdateRequest(StrictRequestModel):
    first_name: str | None = Field(default=None, min_length=1, max_length=100)
    last_name: str | None = Field(default=None, min_length=1, max_length=100)
    phone: str | None = Field(default=None, max_length=32)
    role: StaffRole | None = None

    @model_validator(mode="after")
    def validate_changes(self) -> StaffUpdateRequest:
        if not self.model_fields_set:
            raise ValueError("at least one staff field must be provided")
        required_fields = {"first_name", "last_name", "role"}
        if any(
            getattr(self, field_name) is None
            for field_name in required_fields & self.model_fields_set
        ):
            raise ValueError("required staff fields cannot be null")
        return self


class StaffResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    organization_id: uuid.UUID
    email: EmailStr
    first_name: str
    last_name: str
    phone: str | None
    role: UserRole
    status: UserStatus
    created_at: datetime
    updated_at: datetime
    last_login_at: datetime | None

    @field_serializer("created_at", "updated_at", "last_login_at", when_used="json")
    def serialize_timestamp(self, value: datetime | None) -> str | None:
        return utc_isoformat(value)


class InvitationCreateRequest(StrictRequestModel):
    email: EmailStr
    role: StaffRole


class InvitationAcceptRequest(StrictRequestModel):
    token: str = Field(min_length=32, max_length=512)
    password: str = Field(min_length=8, max_length=128)
    first_name: str = Field(min_length=1, max_length=100)
    last_name: str = Field(min_length=1, max_length=100)
    phone: str | None = Field(default=None, max_length=32)

    @field_validator("password")
    @classmethod
    def validate_password(cls, value: str) -> str:
        return validate_password_strength(value)


class InvitationResponse(BaseModel):
    id: uuid.UUID
    organization_id: uuid.UUID
    email: EmailStr
    role: StaffRole
    status: Literal["pending", "expired", "accepted", "revoked"]
    expires_at: datetime
    accepted_at: datetime | None = None
    revoked_at: datetime | None = None
    invited_by_user_id: uuid.UUID
    created_at: datetime
    updated_at: datetime
    invitation_url: str | None = None

    @field_serializer(
        "expires_at",
        "accepted_at",
        "revoked_at",
        "created_at",
        "updated_at",
        when_used="json",
    )
    def serialize_timestamp(self, value: datetime | None) -> str | None:
        return utc_isoformat(value)


class InvitationAcceptanceResponse(BaseModel):
    staff: StaffResponse
