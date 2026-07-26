from __future__ import annotations

import re
import uuid
from datetime import date, datetime
from typing import Literal

from pydantic import ConfigDict, Field, field_validator, model_validator

from app.api.schemas.common import StrictRequestModel

PilotState = Literal["draft", "scheduled", "active", "paused", "completed", "cancelled"]
PilotConversion = Literal[
    "not_assessed",
    "evaluating",
    "extension_requested",
    "converted",
    "not_converted",
]
DemoState = Literal["ready", "running", "completed", "reset"]
PilotHealth = Literal["setup_required", "scheduled", "healthy", "attention", "completed"]
_PACK_NAME = re.compile(r"^[a-z0-9][a-z0-9_.-]{0,79}$")


class PilotRetentionPolicy(StrictRequestModel):
    snapshot_days: int = Field(ge=1, le=3650)
    clip_days: int = Field(ge=1, le=3650)
    metadata_days: int = Field(ge=1, le=3650)


class PilotNotificationPolicy(StrictRequestModel):
    channels: list[Literal["in_app", "email", "whatsapp"]] = Field(min_length=1, max_length=3)
    critical_events_immediate: bool = True
    response_target_minutes: int = Field(default=15, ge=1, le=1440)

    @field_validator("channels")
    @classmethod
    def unique_channels(cls, value: list[str]) -> list[str]:
        if len(value) != len(set(value)):
            raise ValueError("notification channels must be unique")
        return value


class PilotHardwareProfile(StrictRequestModel):
    profile: Literal["cpu", "intel_openvino", "nvidia_cuda", "nvidia_tensorrt_future"]
    cpu: str = Field(min_length=1, max_length=160)
    accelerator: str | None = Field(default=None, max_length=160)
    ram_gb: float | None = Field(default=None, gt=0, le=4096)
    operating_system: str = Field(min_length=1, max_length=160)


class PilotWorkspaceUpsertRequest(StrictRequestModel):
    name: str = Field(min_length=1, max_length=160)
    site_id: uuid.UUID
    edge_device_id: uuid.UUID
    camera_ids: list[uuid.UUID] = Field(min_length=2, max_length=5)
    responsible_operator_ids: list[uuid.UUID] = Field(min_length=1, max_length=50)
    enabled_detection_packs: list[str] = Field(min_length=1, max_length=30)
    retention_policy: PilotRetentionPolicy
    notification_policy: PilotNotificationPolicy
    hardware_profile: PilotHardwareProfile
    start_date: date
    end_date: date
    status: PilotState = "draft"
    conversion_state: PilotConversion = "not_assessed"
    known_limitations: list[str] = Field(default_factory=list, max_length=30)

    @field_validator("camera_ids", "responsible_operator_ids")
    @classmethod
    def unique_ids(cls, value: list[uuid.UUID]) -> list[uuid.UUID]:
        if len(value) != len(set(value)):
            raise ValueError("resource ids must be unique")
        return value

    @field_validator("enabled_detection_packs")
    @classmethod
    def valid_detection_packs(cls, value: list[str]) -> list[str]:
        normalized = [item.strip().lower().replace(" ", "_") for item in value]
        if len(normalized) != len(set(normalized)) or any(
            not _PACK_NAME.fullmatch(item) for item in normalized
        ):
            raise ValueError("detection packs must be unique safe identifiers")
        return normalized

    @field_validator("known_limitations")
    @classmethod
    def valid_limitations(cls, value: list[str]) -> list[str]:
        normalized = [" ".join(item.split()) for item in value]
        if any(not item or len(item) > 500 for item in normalized):
            raise ValueError("known limitations must be non-empty and at most 500 characters")
        return normalized

    @model_validator(mode="after")
    def valid_date_range(self) -> PilotWorkspaceUpsertRequest:
        if self.end_date < self.start_date:
            raise ValueError("end_date must be on or after start_date")
        if (self.end_date - self.start_date).days > 366:
            raise ValueError("pilot duration cannot exceed 366 days")
        return self


class PilotCameraSummary(StrictRequestModel):
    id: uuid.UUID
    name: str
    status: str
    enabled: bool


class PilotOperatorSummary(StrictRequestModel):
    id: uuid.UUID
    display_name: str
    role: str
    status: str


class PilotWorkspaceResponse(StrictRequestModel):
    model_config = ConfigDict(extra="forbid")

    id: uuid.UUID
    organization_id: uuid.UUID
    name: str
    status: PilotState
    conversion_state: PilotConversion
    site_id: uuid.UUID
    site_name: str
    edge_device_id: uuid.UUID
    edge_device_name: str
    camera_ids: list[uuid.UUID]
    cameras: list[PilotCameraSummary]
    responsible_operator_ids: list[uuid.UUID]
    responsible_operators: list[PilotOperatorSummary]
    enabled_detection_packs: list[str]
    retention_policy: PilotRetentionPolicy
    notification_policy: PilotNotificationPolicy
    hardware_profile: PilotHardwareProfile
    known_limitations: list[str]
    start_date: date
    end_date: date
    created_at: datetime
    updated_at: datetime


class PilotUsageMetrics(StrictRequestModel):
    range_start: datetime
    range_end: datetime
    camera_count: int
    cameras_connected: int
    camera_uptime_percent: float | None
    processing_hours: float | None
    events_detected: int
    events_reviewed: int
    correct_detections: int
    false_positives: int
    wrong_counts: int
    missed_event_feedback: int
    average_response_seconds: float | None
    average_resolution_seconds: float | None
    weekly_active_operators: int
    copilot_summaries_generated: int
    edge_agent_uptime_percent: float | None
    verified_events: int
    false_alerts_per_camera_day: float | None
    detection_pack_usage: dict[str, int]
    count_mae: float | None
    measurement_notes: list[str]


class PilotDashboardResponse(StrictRequestModel):
    workspace: PilotWorkspaceResponse
    metrics: PilotUsageMetrics
    pilot_health: PilotHealth
    measured_at: datetime


class PilotReportResponse(StrictRequestModel):
    report_version: str
    generated_at: datetime
    pilot_scope: PilotWorkspaceResponse
    hardware: PilotHardwareProfile
    time_range: dict[str, datetime]
    metrics: PilotUsageMetrics
    operator_feedback: dict[str, int]
    known_limitations: list[str]
    next_recommended_deployment_step: str
    metrics_source_note: str


class MissedEventFeedbackRequest(StrictRequestModel):
    camera_id: uuid.UUID
    detection_pack: str = Field(min_length=1, max_length=80)
    occurred_at: datetime
    context_code: (
        Literal[
            "occlusion",
            "lighting",
            "camera_angle",
            "outside_zone",
            "timing",
            "other_non_identity",
        ]
        | None
    ) = None

    @field_validator("detection_pack")
    @classmethod
    def safe_pack(cls, value: str) -> str:
        normalized = value.strip().lower().replace(" ", "_")
        if not _PACK_NAME.fullmatch(normalized):
            raise ValueError("detection_pack must be a safe identifier")
        return normalized

    @model_validator(mode="before")
    @classmethod
    def reject_identity_fields(cls, value: object) -> object:
        if isinstance(value, dict):
            forbidden = {"name", "identity", "face", "person_id", "licence_plate", "license_plate"}
            if forbidden.intersection(key.lower() for key in value):
                raise ValueError("missed-event feedback must not contain identity data")
        return value


class MissedEventFeedbackResponse(StrictRequestModel):
    id: uuid.UUID
    camera_id: uuid.UUID
    detection_pack: str
    occurred_at: datetime
    created_at: datetime


class OnboardingStep(StrictRequestModel):
    key: Literal[
        "organization",
        "site",
        "edge_agent",
        "camera_metadata",
        "credentials_local",
        "stream_test",
        "zones",
        "detection_pack",
        "alert_rule",
        "first_verified_event",
    ]
    label: str
    complete: bool
    source: Literal["derived", "attested"]
    guidance: str


class PilotOnboardingResponse(StrictRequestModel):
    steps: list[OnboardingStep]
    completed_steps: int
    total_steps: int
    ready_for_live_pilot: bool


class OnboardingAttestationRequest(StrictRequestModel):
    step: Literal["credentials_local", "stream_test"]
    confirmed: Literal[True]


class DemoSessionCreateRequest(StrictRequestModel):
    approved_asset_id: str = Field(min_length=1, max_length=120, pattern=r"^[A-Za-z0-9_.-]+$")
    camera_id: uuid.UUID


class DemoSessionResponse(StrictRequestModel):
    id: uuid.UUID
    organization_id: uuid.UUID
    pilot_id: uuid.UUID
    camera_id: uuid.UUID
    approved_asset_id: str
    status: DemoState
    label: Literal["Demo"] = "Demo"
    started_at: datetime | None
    completed_at: datetime | None
    reset_at: datetime | None
    created_at: datetime
    updated_at: datetime


class DemoDashboardResponse(StrictRequestModel):
    session: DemoSessionResponse
    events: list[dict[str, object]]
    person_count: int | None
    vehicle_count: int | None
    workflow_note: str


class FounderMetricsResponse(StrictRequestModel):
    range_start: datetime
    range_end: datetime
    organizations: int
    active_pilots: int
    cameras_connected: int
    weekly_processing_hours: float | None
    weekly_active_users: int
    verified_events: int
    false_alerts: int
    pilot_conversion_state: dict[str, int]
    measurement_notes: list[str]
