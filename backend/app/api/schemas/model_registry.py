from __future__ import annotations

import math
import re
import uuid
from datetime import datetime
from typing import Literal, get_args

from pydantic import ConfigDict, Field, field_validator, model_validator

from app.api.schemas.common import StrictRequestModel

ReleaseState = Literal[
    "draft", "evaluated", "shadow", "canary", "approved", "deprecated", "revoked"
]
AssignmentScope = Literal["organization", "site", "edge_device", "camera"]
RolloutMode = Literal["active", "shadow", "canary"]
PerformanceSource = Literal["evaluation", "shadow", "canary", "production"]
FeedbackCategory = Literal[
    "correct",
    "false_positive",
    "wrong_count",
    "missed_context",
    "wrong_event_type",
    "uncertain",
    "poor_media",
    "model_failure",
]

_FEEDBACK_CATEGORIES = frozenset(get_args(FeedbackCategory))
_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_SAFE_NAME = re.compile(r"^[a-z0-9][a-z0-9_.-]{0,79}$")
_FORBIDDEN_MODEL_FIELDS = {
    "model_path",
    "weights",
    "weight",
    "artifact",
    "artifact_uri",
    "download_url",
    "url",
    "base64",
    "token",
    "secret",
}


def _finite(value: float | None) -> float | None:
    if value is not None and not math.isfinite(value):
        raise ValueError("metric values must be finite")
    return value


def _safe_mapping(value: dict[str, object], *, depth: int = 0) -> dict[str, object]:
    if depth > 3:
        raise ValueError("metadata nesting is too deep")
    if len(value) > 100:
        raise ValueError("metadata mappings must contain at most 100 keys")
    safe: dict[str, object] = {}
    for key, item in value.items():
        if key.lower() in _FORBIDDEN_MODEL_FIELDS:
            raise ValueError("model weights, locations, credentials, and secrets are not accepted")
        if isinstance(item, dict):
            safe[key] = _safe_mapping({str(k): v for k, v in item.items()}, depth=depth + 1)
        elif isinstance(item, list):
            if len(item) > 100 or any(isinstance(member, dict | list) for member in item):
                raise ValueError("metadata lists must contain bounded scalar values")
            safe[key] = item
        elif isinstance(item, float):
            if not math.isfinite(item):
                raise ValueError("metadata numbers must be finite")
            safe[key] = item
        elif isinstance(item, str | int | bool) or item is None:
            safe[key] = item
        else:
            raise ValueError("metadata contains an unsupported value")
    return safe


class SiteCreateRequest(StrictRequestModel):
    name: str = Field(min_length=1, max_length=255)


class SiteResponse(StrictRequestModel):
    model_config = ConfigDict(from_attributes=True, extra="forbid")

    id: uuid.UUID
    organization_id: uuid.UUID
    name: str
    created_by_user_id: uuid.UUID
    created_at: datetime
    updated_at: datetime


class ModelCreateRequest(StrictRequestModel):
    model_name: str = Field(min_length=1, max_length=120)
    model_type: str = Field(min_length=1, max_length=80)
    version: str = Field(min_length=1, max_length=120)
    sha256: str = Field(min_length=64, max_length=64)
    runtime: str = Field(min_length=1, max_length=80)
    input_shape: list[int | str] = Field(min_length=1, max_length=8)
    output_contract: dict[str, object]
    supported_classes: list[str] = Field(min_length=1, max_length=200)
    license: str = Field(min_length=1, max_length=255)
    dataset_version: str = Field(min_length=1, max_length=120)
    evaluation_report_version: str | None = Field(default=None, max_length=120)
    target_hardware: list[str] = Field(min_length=1, max_length=40)

    @model_validator(mode="before")
    @classmethod
    def reject_weight_fields(cls, value: object) -> object:
        if isinstance(value, dict) and _FORBIDDEN_MODEL_FIELDS.intersection(value):
            raise ValueError(
                "model weights or artifact locations must not be stored in the registry"
            )
        return value

    @field_validator("sha256")
    @classmethod
    def normalize_sha256(cls, value: str) -> str:
        normalized = value.lower()
        if not _SHA256.fullmatch(normalized):
            raise ValueError("sha256 must contain exactly 64 hexadecimal characters")
        return normalized

    @field_validator("supported_classes", "target_hardware")
    @classmethod
    def unique_values(cls, value: list[str]) -> list[str]:
        normalized = [item.strip() for item in value if item.strip()]
        if (
            not normalized
            or len(normalized) != len(set(normalized))
            or any(len(item) > 120 for item in normalized)
        ):
            raise ValueError("values must be non-empty and unique")
        return normalized

    @field_validator("input_shape")
    @classmethod
    def valid_input_shape(cls, value: list[int | str]) -> list[int | str]:
        for dimension in value:
            if isinstance(dimension, int):
                if dimension <= 0:
                    raise ValueError("numeric input dimensions must be positive")
            elif not _SAFE_NAME.fullmatch(dimension.lower()):
                raise ValueError("symbolic input dimensions must be safe identifiers")
        return value

    @field_validator("output_contract")
    @classmethod
    def safe_output_contract(cls, value: dict[str, object]) -> dict[str, object]:
        if not value:
            raise ValueError("output_contract must not be empty")
        return _safe_mapping(value)


class ModelResponse(StrictRequestModel):
    id: uuid.UUID
    organization_id: uuid.UUID
    model_name: str
    model_type: str
    version: str
    sha256: str
    runtime: str
    input_shape: list[object]
    output_contract: dict[str, object]
    supported_classes: list[str]
    license: str
    dataset_version: str
    evaluation_report_version: str | None
    target_hardware: list[str]
    release_status: ReleaseState
    created_by_user_id: uuid.UUID
    approved_by_user_id: uuid.UUID | None
    approved_at: datetime | None
    created_at: datetime
    updated_at: datetime


class ReleaseTransitionRequest(StrictRequestModel):
    target_status: ReleaseState
    evaluation_report_version: str | None = Field(default=None, max_length=120)
    evaluation_evidence: dict[str, object] | None = None

    @field_validator("evaluation_evidence")
    @classmethod
    def safe_evidence(cls, value: dict[str, object] | None) -> dict[str, object] | None:
        return None if value is None else _safe_mapping(value)


class ReleaseTransitionResponse(StrictRequestModel):
    id: uuid.UUID
    model_id: uuid.UUID
    from_status: ReleaseState
    to_status: ReleaseState
    changed_by_user_id: uuid.UUID
    evaluation_evidence: dict[str, object] | None
    created_at: datetime


class AssignmentCreateRequest(StrictRequestModel):
    model_id: uuid.UUID
    detection_pack: str = Field(min_length=1, max_length=80)
    scope: AssignmentScope
    rollout_mode: RolloutMode
    site_id: uuid.UUID | None = None
    edge_device_id: uuid.UUID | None = None
    camera_id: uuid.UUID | None = None

    @field_validator("detection_pack")
    @classmethod
    def safe_pack_name(cls, value: str) -> str:
        normalized = value.strip().lower().replace(" ", "_")
        if not _SAFE_NAME.fullmatch(normalized):
            raise ValueError("detection_pack must be a safe lowercase identifier")
        return normalized

    @model_validator(mode="after")
    def validate_target(self) -> AssignmentCreateRequest:
        targets = {
            "site": self.site_id,
            "edge_device": self.edge_device_id,
            "camera": self.camera_id,
        }
        if self.scope == "organization" and any(targets.values()):
            raise ValueError("organization assignments cannot include a target id")
        if self.scope != "organization" and targets[self.scope] is None:
            raise ValueError(f"{self.scope}_id is required for this assignment scope")
        if sum(value is not None for value in targets.values()) != int(
            self.scope != "organization"
        ):
            raise ValueError("exactly one target id must match the assignment scope")
        if self.rollout_mode == "canary" and self.scope != "camera":
            raise ValueError("canary assignments must target one camera")
        return self


class AssignmentResponse(StrictRequestModel):
    id: uuid.UUID
    organization_id: uuid.UUID
    model_id: uuid.UUID
    detection_pack: str
    scope: AssignmentScope
    rollout_mode: RolloutMode
    site_id: uuid.UUID | None
    edge_device_id: uuid.UUID | None
    camera_id: uuid.UUID | None
    assigned_by_user_id: uuid.UUID
    is_active: bool
    alerts_enabled: bool
    supersedes_assignment_id: uuid.UUID | None
    rollback_of_assignment_id: uuid.UUID | None
    deactivated_at: datetime | None
    rolled_back_at: datetime | None
    rolled_back_by_user_id: uuid.UUID | None
    created_at: datetime
    updated_at: datetime


class PerformanceReportRequest(StrictRequestModel):
    source_report_id: str = Field(min_length=1, max_length=160)
    model_id: uuid.UUID
    comparison_model_id: uuid.UUID | None = None
    assignment_id: uuid.UUID | None = None
    camera_id: uuid.UUID | None = None
    source: PerformanceSource
    window_start: datetime
    window_end: datetime
    labelled_sample_count: int | None = Field(default=None, ge=0)
    camera_count: int = Field(ge=1, le=100000)
    camera_hours: float | None = Field(default=None, gt=0)
    precision: float | None = Field(default=None, ge=0, le=1)
    recall: float | None = Field(default=None, ge=0, le=1)
    count_mae: float | None = Field(default=None, ge=0)
    false_alerts_per_camera_hour: float | None = Field(default=None, ge=0)
    event_delay_ms: float | None = Field(default=None, ge=0)
    inference_latency_ms: float | None = Field(default=None, ge=0)
    hardware: dict[str, object] = Field(default_factory=dict)
    feedback_distribution: dict[str, int] | None = None
    regression_metrics: dict[str, float] | None = None

    @field_validator(
        "precision",
        "recall",
        "count_mae",
        "false_alerts_per_camera_hour",
        "event_delay_ms",
        "inference_latency_ms",
    )
    @classmethod
    def finite_metric(cls, value: float | None) -> float | None:
        return _finite(value)

    @field_validator("hardware")
    @classmethod
    def safe_hardware(cls, value: dict[str, object]) -> dict[str, object]:
        return _safe_mapping(value)

    @field_validator("feedback_distribution")
    @classmethod
    def valid_feedback_distribution(cls, value: dict[str, int] | None) -> dict[str, int] | None:
        if value is not None and any(key not in _FEEDBACK_CATEGORIES for key in value):
            raise ValueError("feedback categories are invalid")
        if value is not None and any(count < 0 for count in value.values()):
            raise ValueError("feedback counts cannot be negative")
        return value

    @field_validator("regression_metrics")
    @classmethod
    def valid_regression_metrics(cls, value: dict[str, float] | None) -> dict[str, float] | None:
        if value is None:
            return None
        if len(value) > 100 or any(not math.isfinite(metric) for metric in value.values()):
            raise ValueError("regression metrics must be bounded finite values")
        return value

    @model_validator(mode="after")
    def validate_measurement_context(self) -> PerformanceReportRequest:
        if self.window_end <= self.window_start:
            raise ValueError("window_end must be after window_start")
        if (
            self.precision is not None or self.recall is not None
        ) and not self.labelled_sample_count:
            raise ValueError("labelled_sample_count is required for precision or recall")
        if self.false_alerts_per_camera_hour is not None and self.camera_hours is None:
            raise ValueError("camera_hours is required for false alerts per camera-hour")
        if self.source in {"shadow", "canary"} and self.assignment_id is None:
            raise ValueError("assignment_id is required for shadow and canary reports")
        return self


class PerformanceReportResponse(PerformanceReportRequest):
    id: uuid.UUID
    organization_id: uuid.UUID
    edge_device_id: uuid.UUID | None
    created_at: datetime
    updated_at: datetime


class EventFeedbackRequest(StrictRequestModel):
    category: FeedbackCategory

    @model_validator(mode="before")
    @classmethod
    def reject_identity_fields(cls, value: object) -> object:
        if isinstance(value, dict):
            forbidden = {"name", "identity", "person_id", "face", "license_plate", "licence_plate"}
            if forbidden.intersection(value):
                raise ValueError("feedback must not contain identity fields")
        return value


class EventFeedbackResponse(StrictRequestModel):
    id: uuid.UUID
    event_id: uuid.UUID
    user_id: uuid.UUID
    model_id: uuid.UUID | None
    assignment_id: uuid.UUID | None
    category: FeedbackCategory
    created_at: datetime


class EdgeModelAssignment(StrictRequestModel):
    assignment_id: uuid.UUID
    detection_pack: str
    rollout_mode: RolloutMode
    alerts_enabled: bool
    model_id: uuid.UUID
    model_name: str
    model_type: str
    version: str
    sha256: str
    runtime: str
    input_shape: list[object]
    output_contract: dict[str, object]
    supported_classes: list[str]
    license: str
    dataset_version: str
    evaluation_report_version: str | None
    target_hardware: list[str]


class ModelDashboardItem(StrictRequestModel):
    model: ModelResponse
    latest_report: PerformanceReportResponse | None
    feedback_distribution: dict[str, int]
    regressions: dict[str, float] | None
    active_camera_count: int


class ModelDashboardResponse(StrictRequestModel):
    models: list[ModelDashboardItem]
    assignments: list[AssignmentResponse]
    measured_report_count: int
    unmeasured_notice: str
