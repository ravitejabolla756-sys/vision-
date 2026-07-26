from __future__ import annotations

import math
import uuid
from datetime import date, datetime
from typing import Literal

from pydantic import Field, field_validator, model_validator

from app.api.schemas.common import StrictRequestModel

MetricTypeLiteral = Literal["occupancy", "entries", "exits"]
MetricIngestStatus = Literal["accepted", "duplicate", "rejected"]
MetricGroupBy = Literal["camera", "zone"]


class EdgeMetricItem(StrictRequestModel):
    idempotency_key: str = Field(min_length=1, max_length=255)
    camera_id: uuid.UUID
    zone_id: uuid.UUID | None = None
    metric_type: MetricTypeLiteral
    bucket_start: datetime
    bucket_seconds: int = Field(gt=0, le=86400)
    value: int = Field(ge=0)
    minimum_value: int | None = Field(default=None, ge=0)
    maximum_value: int | None = Field(default=None, ge=0)
    last_value: int | None = Field(default=None, ge=0)
    sample_count: int = Field(gt=0, le=100000)

    @model_validator(mode="before")
    @classmethod
    def reject_unsafe_fields(cls, value: object) -> object:
        if isinstance(value, dict):
            forbidden = {
                "organization_id",
                "edge_device_id",
                "name",
                "student_id",
                "student_name",
                "person_name",
                "person_id",
                "employee_name",
                "employee_id",
                "visitor_name",
                "visitor_id",
                "driver_name",
                "driver_id",
                "track_id",
                "tracking_id",
                "bounding_box",
                "bbox",
                "frame",
                "image",
                "video",
                "base64",
                "rtsp_url",
                "credential",
            }
            unsafe = forbidden.intersection({key.lower() for key in value})
            if unsafe:
                raise ValueError(
                    "metric payload cannot contain identity, frame, or credential data"
                )
        return value

    @model_validator(mode="after")
    def validate_metric_values(self) -> EdgeMetricItem:
        if self.metric_type in {"entries", "exits"} and any(
            value is not None for value in (self.minimum_value, self.maximum_value, self.last_value)
        ):
            raise ValueError("entry and exit delta metrics cannot include gauge fields")
        if self.metric_type == "occupancy":
            if (
                self.minimum_value is not None
                and self.maximum_value is not None
                and self.minimum_value > self.maximum_value
            ):
                raise ValueError("minimum_value cannot exceed maximum_value")
            if self.minimum_value is not None and self.value < self.minimum_value:
                raise ValueError("occupancy value cannot be less than minimum_value")
            if self.maximum_value is not None and self.value > self.maximum_value:
                raise ValueError("occupancy value cannot exceed maximum_value")
        return self

    @field_validator("value", "minimum_value", "maximum_value", "last_value")
    @classmethod
    def reject_non_finite_int(cls, value: int | None) -> int | None:
        if value is not None and not math.isfinite(float(value)):
            raise ValueError("metric values must be finite")
        return value


class EdgeMetricBatchRequest(StrictRequestModel):
    metrics: list[EdgeMetricItem] = Field(min_length=1)


class EdgeMetricIngestItemResult(StrictRequestModel):
    idempotency_key: str
    status: MetricIngestStatus
    code: str | None = None
    metric_bucket_id: uuid.UUID | None = None


class EdgeMetricBatchResponse(StrictRequestModel):
    accepted_count: int = Field(ge=0)
    duplicate_count: int = Field(ge=0)
    rejected_count: int = Field(ge=0)
    results: list[EdgeMetricIngestItemResult]


class CurrentMetricSource(StrictRequestModel):
    camera_id: uuid.UUID
    zone_id: uuid.UUID | None
    occupancy: int | None
    occupancy_bucket_start: datetime | None
    occupancy_received_at: datetime | None
    occupancy_stale: bool
    entries_today: int
    exits_today: int


class MetricCurrentResponse(StrictRequestModel):
    timezone: str
    local_date: date
    stale_after_seconds: int
    sources: list[CurrentMetricSource]


class MetricSummaryResponse(StrictRequestModel):
    timezone: str
    from_timestamp: datetime
    to_timestamp: datetime
    occupancy_average: int | None
    occupancy_peak: int | None
    occupancy_latest: int | None
    total_entries: int
    total_exits: int
    bucket_count: int
    sample_count: int


class MetricTimeseriesPoint(StrictRequestModel):
    bucket_start: datetime
    metric_type: MetricTypeLiteral
    value: int | None
    peak_value: int | None = None
    latest_value: int | None = None
    bucket_count: int
    sample_count: int


class MetricTimeseriesResponse(StrictRequestModel):
    timezone: str
    interval_seconds: int
    points: list[MetricTimeseriesPoint]


class MetricBreakdownItem(StrictRequestModel):
    group_id: uuid.UUID | None
    group_name: str | None
    occupancy_average: int | None
    occupancy_peak: int | None
    total_entries: int
    total_exits: int
    bucket_count: int


class MetricBreakdownResponse(StrictRequestModel):
    timezone: str
    group_by: MetricGroupBy
    items: list[MetricBreakdownItem]


class MetricMaintenanceResult(StrictRequestModel):
    dirty_days_processed: int
    rollups_upserted: int
    raw_deleted: int
    rollups_deleted: int
