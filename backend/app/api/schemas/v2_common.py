from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import ConfigDict, Field, field_validator

from app.api.schemas.common import StrictRequestModel
from app.api.schemas.v2_safety import validate_safe_mapping, validate_safe_text

V2UserRole = Literal["owner", "admin", "operator", "viewer"]
V2FailureCode = Literal[
    "validation_failed",
    "permission_denied",
    "not_found",
    "conflict",
    "cancelled",
    "expired",
    "edge_offline",
    "source_unavailable",
    "insufficient_recording",
    "export_failed",
    "deployment_failed",
    "provider_unavailable",
]


class V2ListQuery(StrictRequestModel):
    """Reusable cursor pagination query matching the existing API convention."""

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "limit": 50,
                    "cursor": "eyJjcmVhdGVkX2F0IjoiMjAyNi0wNy0yOVQxMjo",
                }
            ]
        }
    )

    limit: int = Field(default=50, ge=1, le=100)
    cursor: str | None = Field(
        default=None,
        min_length=1,
        max_length=512,
        pattern=r"^[A-Za-z0-9_-]+$",
    )


class V2EffectivePermissions(StrictRequestModel):
    """Server-derived permissions returned for the selected resource scope."""

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "role": "operator",
                    "can_view_live": True,
                    "can_view_recordings": True,
                    "can_export_clips": True,
                    "can_share_clips": False,
                    "can_search": True,
                    "can_manage_monitoring_agents": False,
                    "can_manage_incidents": True,
                    "can_view_runtime_telemetry": False,
                }
            ]
        }
    )

    role: V2UserRole
    can_view_live: bool
    can_view_recordings: bool
    can_export_clips: bool
    can_share_clips: bool
    can_search: bool
    can_manage_monitoring_agents: bool
    can_manage_incidents: bool
    can_view_runtime_telemetry: bool


class V2Failure(StrictRequestModel):
    """Bounded client-safe operation failure without diagnostic or secret content."""

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "failure_code": "edge_offline",
                    "message": "The camera edge device is currently unavailable.",
                    "retryable": True,
                    "failed_at": "2026-07-29T12:00:00Z",
                    "details": {"retry_after_seconds": 30},
                }
            ]
        }
    )

    failure_code: V2FailureCode
    message: str = Field(min_length=1, max_length=300)
    retryable: bool
    failed_at: datetime
    details: dict[str, object] = Field(default_factory=dict)

    @field_validator("message")
    @classmethod
    def safe_message(cls, value: str) -> str:
        return validate_safe_text(value)

    @field_validator("details")
    @classmethod
    def safe_details(cls, value: dict[str, object]) -> dict[str, object]:
        return validate_safe_mapping(value)
