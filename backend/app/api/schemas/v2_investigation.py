from __future__ import annotations

import re
import uuid
from datetime import datetime
from typing import Literal

from pydantic import ConfigDict, Field, field_validator, model_validator

from app.api.schemas.common import StrictRequestModel
from app.api.schemas.v2_safety import validate_safe_mapping, validate_safe_text

ObjectClass = Literal["person", "bicycle", "motorcycle", "car", "bus", "truck"]
Direction = Literal["entry", "exit", "unknown"]
SearchStatus = Literal["queued", "running", "completed", "failed", "cancelled"]
AgentStatus = Literal["draft", "evaluated", "active", "paused", "deprecated"]
EvaluationStatus = Literal["not_evaluated", "passed", "failed", "expired"]
MonitoringCapability = Literal[
    "person_presence",
    "person_counting",
    "vehicle_counting",
    "line_crossing",
    "zone_entry",
    "occupancy",
]
AgentDeploymentStatus = Literal["queued", "deploying", "active", "paused", "failed", "revoked"]
AgentDeploymentFailureCode = Literal[
    "validation_failed",
    "edge_offline",
    "provider_unavailable",
    "deployment_failed",
]
IncidentStatus = Literal["open", "acknowledged", "investigating", "resolved", "closed"]
IncidentSeverity = Literal["low", "medium", "high", "critical"]
EvidenceType = Literal["event", "clip", "search_result", "snapshot", "file"]
EvidenceKind = Literal["event", "clip", "recording_segment"]
_SHA256 = re.compile(r"^[0-9a-f]{64}$")


class StructuredSearchFilters(StrictRequestModel):
    from_time: datetime
    to_time: datetime
    site_ids: list[uuid.UUID] = Field(default_factory=list, max_length=50)
    camera_ids: list[uuid.UUID] = Field(default_factory=list, max_length=100)
    zone_ids: list[uuid.UUID] = Field(default_factory=list, max_length=100)
    object_classes: list[ObjectClass] = Field(default_factory=list, max_length=6)
    directions: list[Direction] = Field(default_factory=list, max_length=3)
    event_types: list[str] = Field(default_factory=list, max_length=30)
    minimum_count: int | None = Field(default=None, ge=1, le=100000)

    @field_validator("event_types")
    @classmethod
    def safe_event_types(cls, value: list[str]) -> list[str]:
        if any(not item or len(item) > 120 for item in value):
            raise ValueError("event_types must contain bounded non-empty values")
        return [validate_safe_text(item) for item in value]

    @model_validator(mode="after")
    def bounded_time_range(self) -> StructuredSearchFilters:
        duration = (self.to_time - self.from_time).total_seconds()
        if duration <= 0:
            raise ValueError("to_time must be after from_time")
        if duration > 31 * 24 * 60 * 60:
            raise ValueError("one search job may cover at most 31 days")
        return self


class SearchJobCreateRequest(StrictRequestModel):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "query_text": "vehicles entering the north gate this morning",
                    "filters": {
                        "from_time": "2026-07-29T06:00:00Z",
                        "to_time": "2026-07-29T12:00:00Z",
                        "object_classes": ["car", "bus", "truck"],
                        "directions": ["entry"],
                    },
                }
            ]
        }
    )

    query_text: str | None = Field(default=None, min_length=1, max_length=1000)
    filters: StructuredSearchFilters

    @field_validator("query_text")
    @classmethod
    def privacy_safe_query(cls, value: str | None) -> str | None:
        return validate_safe_text(value) if value is not None else None


class SearchJobResponse(StrictRequestModel):
    model_config = ConfigDict(from_attributes=True, extra="forbid")

    id: uuid.UUID
    organization_id: uuid.UUID
    requested_by_user_id: uuid.UUID
    query_text: str | None
    structured_filters: dict[str, object]
    interpreted_filters: dict[str, object] | None
    status: SearchStatus
    result_count: int
    started_at: datetime | None
    completed_at: datetime | None
    expires_at: datetime | None
    error_code: str | None = Field(
        max_length=100,
        pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,99}$",
    )
    failed_at: datetime | None
    created_at: datetime
    updated_at: datetime

    @model_validator(mode="after")
    def valid_failure_state(self) -> SearchJobResponse:
        if self.status == "failed" and (self.error_code is None or self.failed_at is None):
            raise ValueError("failed search jobs require a failure code and timestamp")
        return self


class SearchResultResponse(StrictRequestModel):
    model_config = ConfigDict(from_attributes=True, extra="forbid")

    id: uuid.UUID
    organization_id: uuid.UUID
    search_job_id: uuid.UUID
    camera_id: uuid.UUID
    event_id: uuid.UUID | None
    clip_id: uuid.UUID | None
    recording_segment_id: uuid.UUID | None
    evidence_kind: EvidenceKind
    occurred_at: datetime
    rank: int
    model_score: float | None
    match_summary: dict[str, object]
    created_at: datetime
    updated_at: datetime

    @model_validator(mode="after")
    def reference_matches_kind(self) -> SearchResultResponse:
        references = {
            "event": self.event_id,
            "clip": self.clip_id,
            "recording_segment": self.recording_segment_id,
        }
        if (
            references[self.evidence_kind] is None
            or sum(reference is not None for reference in references.values()) != 1
        ):
            raise ValueError("exactly one evidence reference must match evidence_kind")
        return self


class MonitoringAgentCreateRequest(StrictRequestModel):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "name": "North gate vehicle entry",
                    "intent": "Create a reviewed event when a vehicle crosses the entry line.",
                }
            ]
        }
    )

    name: str = Field(min_length=1, max_length=255)
    intent: str = Field(min_length=1, max_length=2000)

    @field_validator("name", "intent")
    @classmethod
    def approved_intent(cls, value: str) -> str:
        return validate_safe_text(value, reject_unvalidated_capabilities=True)


class MonitoringAgentVersionCreateRequest(StrictRequestModel):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "capability": "vehicle_counting",
                    "rule_config": {"minimum_count": 1, "direction": "entry"},
                    "provider_requirements": {"runtime": "onnx_cpu"},
                    "evidence_pre_seconds": 5,
                    "evidence_post_seconds": 10,
                }
            ]
        }
    )

    capability: MonitoringCapability
    rule_config: dict[str, object]
    provider_requirements: dict[str, object] = Field(default_factory=dict)
    evidence_pre_seconds: int = Field(default=5, ge=0, le=120)
    evidence_post_seconds: int = Field(default=10, ge=0, le=120)

    @field_validator("rule_config", "provider_requirements")
    @classmethod
    def safe_config(cls, value: dict[str, object]) -> dict[str, object]:
        return validate_safe_mapping(value, reject_unvalidated_capabilities=True)


class MonitoringAgentResponse(StrictRequestModel):
    model_config = ConfigDict(from_attributes=True, extra="forbid")

    id: uuid.UUID
    organization_id: uuid.UUID
    created_by_user_id: uuid.UUID
    name: str
    intent: str
    status: AgentStatus
    created_at: datetime
    updated_at: datetime
    deleted_at: datetime | None


class MonitoringAgentVersionResponse(StrictRequestModel):
    model_config = ConfigDict(from_attributes=True, extra="forbid")

    id: uuid.UUID
    organization_id: uuid.UUID
    agent_id: uuid.UUID
    created_by_user_id: uuid.UUID
    version_number: int
    capability: MonitoringCapability
    rule_config: dict[str, object]
    provider_requirements: dict[str, object]
    evidence_pre_seconds: int
    evidence_post_seconds: int
    evaluation_status: EvaluationStatus
    last_validated_at: datetime | None
    published_at: datetime | None
    created_at: datetime
    updated_at: datetime


class MonitoringAgentAssignmentRequest(StrictRequestModel):
    site_id: uuid.UUID | None = None
    camera_id: uuid.UUID | None = None
    zone_id: uuid.UUID | None = None
    schedule_config: dict[str, object] | None = None
    enabled: bool = True

    @model_validator(mode="after")
    def one_scope(self) -> MonitoringAgentAssignmentRequest:
        if (self.site_id is None) == (self.camera_id is None):
            raise ValueError("exactly one of site_id or camera_id is required")
        if self.zone_id is not None and self.camera_id is None:
            raise ValueError("zone_id requires a camera assignment")
        return self

    @field_validator("schedule_config")
    @classmethod
    def safe_schedule(cls, value: dict[str, object] | None) -> dict[str, object] | None:
        if value is None:
            return None
        return validate_safe_mapping(value, reject_unvalidated_capabilities=True)


class MonitoringAgentAssignmentResponse(StrictRequestModel):
    model_config = ConfigDict(from_attributes=True, extra="forbid")

    id: uuid.UUID
    organization_id: uuid.UUID
    agent_version_id: uuid.UUID
    site_id: uuid.UUID | None
    camera_id: uuid.UUID | None
    zone_id: uuid.UUID | None
    assigned_by_user_id: uuid.UUID
    schedule_config: dict[str, object] | None
    enabled: bool
    created_at: datetime
    updated_at: datetime


class MonitoringAgentDeploymentCreateRequest(StrictRequestModel):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "agent_version_id": "704fe42c-3d04-40c3-b5db-3e14b56872f3",
                    "edge_device_id": "ad983b50-0b82-4238-bad0-3f27a37baa0c",
                    "camera_id": "4248ff0d-ac59-4630-a425-e7244b1db29f",
                    "config_sha256": "b" * 64,
                }
            ]
        }
    )

    agent_version_id: uuid.UUID
    edge_device_id: uuid.UUID
    camera_id: uuid.UUID
    config_sha256: str = Field(min_length=64, max_length=64)

    @field_validator("config_sha256")
    @classmethod
    def valid_config_sha256(cls, value: str) -> str:
        normalized = value.lower()
        if not _SHA256.fullmatch(normalized):
            raise ValueError("config_sha256 must be 64 hexadecimal characters")
        return normalized


class MonitoringAgentDeploymentResponse(StrictRequestModel):
    model_config = ConfigDict(from_attributes=True, extra="forbid")

    id: uuid.UUID
    organization_id: uuid.UUID
    site_id: uuid.UUID
    edge_device_id: uuid.UUID
    camera_id: uuid.UUID
    agent_version_id: uuid.UUID
    deployed_by_user_id: uuid.UUID
    config_sha256: str
    status: AgentDeploymentStatus
    failure_code: AgentDeploymentFailureCode | None
    deployment_started_at: datetime | None
    activated_at: datetime | None
    failed_at: datetime | None
    deactivated_at: datetime | None
    created_at: datetime
    updated_at: datetime

    @model_validator(mode="after")
    def valid_lifecycle(self) -> MonitoringAgentDeploymentResponse:
        if self.status == "failed" and (self.failure_code is None or self.failed_at is None):
            raise ValueError("failed deployments require a failure code and timestamp")
        if self.status == "active" and self.activated_at is None:
            raise ValueError("active deployments require an activation timestamp")
        return self


class IncidentCreateRequest(StrictRequestModel):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "site_id": "f26a8949-cbb4-4a12-97d0-eb36a5eb9c7c",
                    "title": "Restricted-area entry review",
                    "description": "Operator review required.",
                    "severity": "medium",
                }
            ]
        }
    )

    site_id: uuid.UUID | None = None
    title: str = Field(min_length=1, max_length=255)
    description: str | None = Field(default=None, max_length=5000)
    severity: IncidentSeverity = "medium"
    owner_user_id: uuid.UUID | None = None

    @field_validator("title", "description")
    @classmethod
    def privacy_safe_text(cls, value: str | None) -> str | None:
        return validate_safe_text(value) if value is not None else None


class IncidentResponse(StrictRequestModel):
    model_config = ConfigDict(from_attributes=True, extra="forbid")

    id: uuid.UUID
    organization_id: uuid.UUID
    site_id: uuid.UUID | None
    created_by_user_id: uuid.UUID
    owner_user_id: uuid.UUID | None
    title: str
    description: str | None
    severity: IncidentSeverity
    status: IncidentStatus
    acknowledged_at: datetime | None
    resolved_at: datetime | None
    closed_at: datetime | None
    created_at: datetime
    updated_at: datetime
    deleted_at: datetime | None


class IncidentEvidenceCreateRequest(StrictRequestModel):
    evidence_type: EvidenceType
    event_id: uuid.UUID | None = None
    clip_id: uuid.UUID | None = None
    search_result_id: uuid.UUID | None = None
    event_media_id: uuid.UUID | None = None
    title: str | None = Field(default=None, max_length=255)
    note: str | None = Field(default=None, max_length=2000)

    @field_validator("title", "note")
    @classmethod
    def privacy_safe_text(cls, value: str | None) -> str | None:
        return validate_safe_text(value) if value is not None else None

    @model_validator(mode="after")
    def reference_matches_type(self) -> IncidentEvidenceCreateRequest:
        references = {
            "event": self.event_id,
            "clip": self.clip_id,
            "search_result": self.search_result_id,
            "event_media": self.event_media_id,
        }
        expected = (
            "event_media" if self.evidence_type in {"snapshot", "file"} else self.evidence_type
        )
        if (
            references[expected] is None
            or sum(reference is not None for reference in references.values()) != 1
        ):
            raise ValueError("exactly one evidence reference must match evidence_type")
        return self


class IncidentEvidenceResponse(StrictRequestModel):
    model_config = ConfigDict(from_attributes=True, extra="forbid")

    id: uuid.UUID
    organization_id: uuid.UUID
    incident_id: uuid.UUID
    added_by_user_id: uuid.UUID
    evidence_type: EvidenceType
    event_id: uuid.UUID | None
    clip_id: uuid.UUID | None
    search_result_id: uuid.UUID | None
    event_media_id: uuid.UUID | None
    title: str | None
    note: str | None
    created_at: datetime
    updated_at: datetime
