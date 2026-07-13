from __future__ import annotations

import hashlib
import json
import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from fastapi import status
from sqlalchemy import delete, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from sqlalchemy.sql.elements import ColumnElement

from app.api.errors import ApiError
from app.api.schemas.metrics import (
    CurrentMetricSource,
    EdgeMetricBatchRequest,
    EdgeMetricBatchResponse,
    EdgeMetricIngestItemResult,
    EdgeMetricItem,
    MetricBreakdownItem,
    MetricBreakdownResponse,
    MetricCurrentResponse,
    MetricMaintenanceResult,
    MetricSummaryResponse,
    MetricTimeseriesPoint,
    MetricTimeseriesResponse,
)
from app.core.config import Settings
from app.db.enums import CameraStatus, DeviceStatus, MetricType
from app.db.models import (
    Camera,
    EdgeDevice,
    MetricBucket,
    MetricDailyRollup,
    MetricDirtyDay,
    Organization,
    Zone,
)
from app.services.realtime import RealtimePublisher, publish_metric_updated


def utc_now() -> datetime:
    return datetime.now(UTC)


def ensure_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


@dataclass(slots=True)
class IngestOutcome:
    bucket: MetricBucket | None
    result: EdgeMetricIngestItemResult


class MetricService:
    def __init__(
        self,
        *,
        session: Session,
        settings: Settings,
        realtime_publisher: RealtimePublisher | None = None,
    ) -> None:
        self.session = session
        self.settings = settings
        self.realtime_publisher = realtime_publisher

    def ingest_edge_metrics(
        self, *, device: EdgeDevice, payload: EdgeMetricBatchRequest
    ) -> EdgeMetricBatchResponse:
        if len(payload.metrics) > self.settings.metrics_max_batch_size:
            raise ApiError(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                code="METRICS_BATCH_TOO_LARGE",
                message="Metric batch is too large.",
            )
        accepted = 0
        duplicate = 0
        rejected = 0
        results: list[EdgeMetricIngestItemResult] = []
        published: list[MetricBucket] = []
        for item in payload.metrics:
            outcome = self._ingest_one(device=device, item=item)
            results.append(outcome.result)
            if outcome.result.status == "accepted":
                accepted += 1
                if outcome.bucket is not None:
                    published.append(outcome.bucket)
            elif outcome.result.status == "duplicate":
                duplicate += 1
            else:
                rejected += 1
        self.session.commit()
        for bucket in published:
            publish_metric_updated(self.realtime_publisher, bucket)
        return EdgeMetricBatchResponse(
            accepted_count=accepted,
            duplicate_count=duplicate,
            rejected_count=rejected,
            results=results,
        )

    def current(
        self,
        *,
        organization_id: uuid.UUID,
        camera_id: uuid.UUID | None,
        zone_id: uuid.UUID | None,
    ) -> MetricCurrentResponse:
        organization_tz = self._organization_timezone(organization_id)
        local_date = utc_now().astimezone(ZoneInfo(organization_tz)).date()
        start_utc, end_utc = self._local_day_bounds(local_date, organization_tz)
        self._validate_staff_filters(
            organization_id=organization_id,
            camera_id=camera_id,
            zone_id=zone_id,
        )
        rows = list(
            self.session.scalars(
                select(MetricBucket)
                .where(
                    MetricBucket.organization_id == organization_id,
                    *self._source_filters(camera_id=camera_id, zone_id=zone_id),
                )
                .order_by(MetricBucket.bucket_start.desc())
            )
        )
        latest: dict[tuple[uuid.UUID, uuid.UUID | None], MetricBucket] = {}
        entries: dict[tuple[uuid.UUID, uuid.UUID | None], int] = {}
        exits: dict[tuple[uuid.UUID, uuid.UUID | None], int] = {}
        for row in rows:
            key = (row.camera_id, row.zone_id)
            if row.metric_type == MetricType.OCCUPANCY and key not in latest:
                latest[key] = row
            if start_utc <= ensure_utc(row.bucket_start) < end_utc:
                if row.metric_type == MetricType.ENTRIES:
                    entries[key] = entries.get(key, 0) + row.value
                if row.metric_type == MetricType.EXITS:
                    exits[key] = exits.get(key, 0) + row.value
        keys = sorted(
            set(latest) | set(entries) | set(exits), key=lambda item: (str(item[0]), str(item[1]))
        )
        now = utc_now()
        sources = [
            CurrentMetricSource(
                camera_id=key[0],
                zone_id=key[1],
                occupancy=latest[key].value if key in latest else None,
                occupancy_bucket_start=latest[key].bucket_start if key in latest else None,
                occupancy_received_at=latest[key].received_at if key in latest else None,
                occupancy_stale=(
                    True
                    if key not in latest
                    else now - ensure_utc(latest[key].received_at)
                    > timedelta(seconds=self.settings.metrics_current_stale_seconds)
                ),
                entries_today=entries.get(key, 0),
                exits_today=exits.get(key, 0),
            )
            for key in keys
        ]
        return MetricCurrentResponse(
            timezone=organization_tz,
            local_date=local_date,
            stale_after_seconds=self.settings.metrics_current_stale_seconds,
            sources=sources,
        )

    def summary(
        self,
        *,
        organization_id: uuid.UUID,
        from_timestamp: datetime,
        to_timestamp: datetime,
        camera_id: uuid.UUID | None,
        zone_id: uuid.UUID | None,
    ) -> MetricSummaryResponse:
        start, end = self._bounded_range(from_timestamp, to_timestamp)
        self._validate_staff_filters(
            organization_id=organization_id,
            camera_id=camera_id,
            zone_id=zone_id,
        )
        rows = self._range_rows(
            organization_id=organization_id,
            start=start,
            end=end,
            camera_id=camera_id,
            zone_id=zone_id,
            metric_type=None,
        )
        occupancy = [row for row in rows if row.metric_type == MetricType.OCCUPANCY]
        entries = sum(row.value for row in rows if row.metric_type == MetricType.ENTRIES)
        exits = sum(row.value for row in rows if row.metric_type == MetricType.EXITS)
        latest = max(occupancy, key=lambda row: row.bucket_start, default=None)
        sample_count = sum(row.sample_count for row in rows)
        weighted_samples = sum(row.sample_count for row in occupancy)
        weighted_sum = sum(row.value * row.sample_count for row in occupancy)
        return MetricSummaryResponse(
            timezone=self._organization_timezone(organization_id),
            from_timestamp=start,
            to_timestamp=end,
            occupancy_average=(
                round(weighted_sum / weighted_samples) if weighted_samples else None
            ),
            occupancy_peak=max((row.maximum_value or row.value for row in occupancy), default=None),
            occupancy_latest=None if latest is None else latest.last_value or latest.value,
            total_entries=entries,
            total_exits=exits,
            bucket_count=len(rows),
            sample_count=sample_count,
        )

    def timeseries(
        self,
        *,
        organization_id: uuid.UUID,
        metric_type: MetricType,
        from_timestamp: datetime,
        to_timestamp: datetime,
        interval_seconds: int,
        camera_id: uuid.UUID | None,
        zone_id: uuid.UUID | None,
    ) -> MetricTimeseriesResponse:
        start, end = self._bounded_range(from_timestamp, to_timestamp)
        if interval_seconds not in self.settings.metrics_allowed_bucket_seconds:
            raise ApiError(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                code="METRICS_INTERVAL_UNSUPPORTED",
                message="Metrics interval is not supported.",
            )
        max_points = int((end - start).total_seconds() // interval_seconds) + 1
        if max_points > self.settings.metrics_max_timeseries_points:
            raise ApiError(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                code="METRICS_POINT_LIMIT_EXCEEDED",
                message="Metrics query would return too many points.",
            )
        self._validate_staff_filters(
            organization_id=organization_id,
            camera_id=camera_id,
            zone_id=zone_id,
        )
        rows = self._range_rows(
            organization_id=organization_id,
            start=start,
            end=end,
            camera_id=camera_id,
            zone_id=zone_id,
            metric_type=metric_type,
        )
        grouped: dict[datetime, list[MetricBucket]] = {}
        for row in rows:
            offset = int((ensure_utc(row.bucket_start) - start).total_seconds())
            bucket = start + timedelta(seconds=(offset // interval_seconds) * interval_seconds)
            grouped.setdefault(bucket, []).append(row)
        points: list[MetricTimeseriesPoint] = []
        for bucket_start in sorted(grouped):
            bucket_rows = grouped[bucket_start]
            if metric_type == MetricType.OCCUPANCY:
                samples = sum(row.sample_count for row in bucket_rows)
                value = round(sum(row.value * row.sample_count for row in bucket_rows) / samples)
                peak = max(row.maximum_value or row.value for row in bucket_rows)
                latest = max(bucket_rows, key=lambda row: row.bucket_start)
                latest_value = latest.last_value or latest.value
            else:
                samples = sum(row.sample_count for row in bucket_rows)
                value = sum(row.value for row in bucket_rows)
                peak = None
                latest_value = None
            points.append(
                MetricTimeseriesPoint(
                    bucket_start=bucket_start,
                    metric_type=metric_type.value,
                    value=value,
                    peak_value=peak,
                    latest_value=latest_value,
                    bucket_count=len(bucket_rows),
                    sample_count=samples,
                )
            )
        return MetricTimeseriesResponse(
            timezone=self._organization_timezone(organization_id),
            interval_seconds=interval_seconds,
            points=points,
        )

    def breakdown(
        self,
        *,
        organization_id: uuid.UUID,
        from_timestamp: datetime,
        to_timestamp: datetime,
        group_by: str,
    ) -> MetricBreakdownResponse:
        start, end = self._bounded_range(from_timestamp, to_timestamp)
        if group_by not in {"camera", "zone"}:
            raise ApiError(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                code="METRICS_GROUP_UNSUPPORTED",
                message="Metrics breakdown group is not supported.",
            )
        rows = self._range_rows(
            organization_id=organization_id,
            start=start,
            end=end,
            camera_id=None,
            zone_id=None,
            metric_type=None,
        )
        names = self._source_names(organization_id=organization_id, group_by=group_by)
        grouped: dict[uuid.UUID | None, list[MetricBucket]] = {}
        for row in rows:
            key = row.camera_id if group_by == "camera" else row.zone_id
            grouped.setdefault(key, []).append(row)
        items: list[MetricBreakdownItem] = []
        for key, bucket_rows in sorted(grouped.items(), key=lambda item: str(item[0])):
            occupancy = [row for row in bucket_rows if row.metric_type == MetricType.OCCUPANCY]
            samples = sum(row.sample_count for row in occupancy)
            items.append(
                MetricBreakdownItem(
                    group_id=key,
                    group_name=names.get(key),
                    occupancy_average=(
                        round(sum(row.value * row.sample_count for row in occupancy) / samples)
                        if samples
                        else None
                    ),
                    occupancy_peak=max(
                        (row.maximum_value or row.value for row in occupancy), default=None
                    ),
                    total_entries=sum(
                        row.value for row in bucket_rows if row.metric_type == MetricType.ENTRIES
                    ),
                    total_exits=sum(
                        row.value for row in bucket_rows if row.metric_type == MetricType.EXITS
                    ),
                    bucket_count=len(bucket_rows),
                )
            )
        return MetricBreakdownResponse(
            timezone=self._organization_timezone(organization_id),
            group_by=group_by,
            items=items,
        )

    def run_maintenance_once(self, *, worker_id: str) -> MetricMaintenanceResult:
        now = utc_now()
        dirty_days = list(
            self.session.scalars(
                select(MetricDirtyDay)
                .where(
                    MetricDirtyDay.next_attempt_at <= now,
                    or_(
                        MetricDirtyDay.locked_at.is_(None),
                        MetricDirtyDay.locked_at < now - timedelta(minutes=5),
                    ),
                )
                .order_by(MetricDirtyDay.next_attempt_at.asc())
                .limit(50)
            )
        )
        rollups = 0
        for dirty in dirty_days:
            dirty.locked_at = now
            dirty.locked_by = worker_id
            dirty.attempt_count += 1
            self.session.flush()
            try:
                rollups += self._recompute_day(dirty)
                dirty.processed_at = utc_now()
                self.session.delete(dirty)
            except Exception:
                dirty.locked_at = None
                dirty.locked_by = None
                dirty.next_attempt_at = utc_now() + timedelta(minutes=5)
                dirty.last_error_code = "rollup_failed"
        raw_deleted = self._delete_expired_raw(now)
        rollups_deleted = self._delete_expired_rollups(now)
        self.session.commit()
        return MetricMaintenanceResult(
            dirty_days_processed=len(dirty_days),
            rollups_upserted=rollups,
            raw_deleted=raw_deleted,
            rollups_deleted=rollups_deleted,
        )

    def _ingest_one(self, *, device: EdgeDevice, item: EdgeMetricItem) -> IngestOutcome:
        payload_hash = self._payload_hash(item)
        logical_key = self._logical_key(item)
        existing = self.session.scalar(
            select(MetricBucket).where(
                MetricBucket.edge_device_id == device.id,
                MetricBucket.edge_idempotency_key == item.idempotency_key,
            )
        )
        if existing is not None:
            if existing.payload_hash != payload_hash:
                return self._rejected(item, "IDEMPOTENCY_CONFLICT")
            return IngestOutcome(
                bucket=existing,
                result=EdgeMetricIngestItemResult(
                    idempotency_key=item.idempotency_key,
                    status="duplicate",
                    metric_bucket_id=existing.id,
                ),
            )
        try:
            camera = self._get_assigned_camera(device=device, camera_id=item.camera_id)
            zone = self._get_zone(
                organization_id=device.organization_id,
                camera_id=camera.id,
                zone_id=item.zone_id,
            )
            self._validate_time(item)
        except ApiError as exc:
            return self._rejected(item, exc.code)
        now = utc_now()
        bucket = MetricBucket(
            organization_id=device.organization_id,
            edge_device_id=device.id,
            camera_id=camera.id,
            zone_id=None if zone is None else zone.id,
            metric_type=MetricType(item.metric_type),
            bucket_start=ensure_utc(item.bucket_start),
            bucket_seconds=item.bucket_seconds,
            value=item.value,
            minimum_value=item.minimum_value,
            maximum_value=item.maximum_value,
            last_value=item.last_value,
            sample_count=item.sample_count,
            edge_idempotency_key=item.idempotency_key,
            logical_key=logical_key,
            payload_hash=payload_hash,
            received_at=now,
        )
        self.session.add(bucket)
        self._mark_dirty_day(
            organization_id=device.organization_id,
            bucket_start=bucket.bucket_start,
        )
        try:
            self.session.flush()
        except IntegrityError:
            self.session.rollback()
            duplicate = self._logical_duplicate(device=device, item=item)
            if duplicate is not None:
                return IngestOutcome(
                    bucket=duplicate,
                    result=EdgeMetricIngestItemResult(
                        idempotency_key=item.idempotency_key,
                        status="duplicate",
                        code="LOGICAL_DUPLICATE",
                        metric_bucket_id=duplicate.id,
                    ),
                )
            return self._rejected(item, "METRIC_CONFLICT")
        return IngestOutcome(
            bucket=bucket,
            result=EdgeMetricIngestItemResult(
                idempotency_key=item.idempotency_key,
                status="accepted",
                metric_bucket_id=bucket.id,
            ),
        )

    def _rejected(self, item: EdgeMetricItem, code: str) -> IngestOutcome:
        return IngestOutcome(
            bucket=None,
            result=EdgeMetricIngestItemResult(
                idempotency_key=item.idempotency_key,
                status="rejected",
                code=code,
            ),
        )

    def _get_assigned_camera(self, *, device: EdgeDevice, camera_id: uuid.UUID) -> Camera:
        camera = self.session.scalar(
            select(Camera).where(
                Camera.id == camera_id,
                Camera.organization_id == device.organization_id,
                Camera.edge_device_id == device.id,
                Camera.deleted_at.is_(None),
            )
        )
        if camera is None:
            raise ApiError(
                status_code=status.HTTP_404_NOT_FOUND,
                code="CAMERA_NOT_FOUND",
                message="Camera was not found.",
            )
        if (
            not camera.enabled
            or camera.deactivated_at is not None
            or camera.status == CameraStatus.DISABLED
        ):
            raise ApiError(
                status_code=status.HTTP_409_CONFLICT,
                code="CAMERA_INACTIVE",
                message="Camera is not active.",
            )
        if device.status == DeviceStatus.DISABLED or device.revoked_at is not None:
            raise ApiError(
                status_code=status.HTTP_403_FORBIDDEN,
                code="EDGE_DEVICE_REVOKED",
                message="Edge device is revoked.",
            )
        return camera

    def _get_zone(
        self,
        *,
        organization_id: uuid.UUID,
        camera_id: uuid.UUID,
        zone_id: uuid.UUID | None,
    ) -> Zone | None:
        if zone_id is None:
            return None
        zone = self.session.scalar(
            select(Zone).where(
                Zone.id == zone_id,
                Zone.organization_id == organization_id,
                Zone.camera_id == camera_id,
                Zone.deleted_at.is_(None),
            )
        )
        if zone is None:
            raise ApiError(
                status_code=status.HTTP_404_NOT_FOUND,
                code="ZONE_NOT_FOUND",
                message="Zone was not found.",
            )
        return zone

    def _validate_time(self, item: EdgeMetricItem) -> None:
        bucket_start = ensure_utc(item.bucket_start)
        if item.bucket_seconds not in self.settings.metrics_allowed_bucket_seconds:
            raise ApiError(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                code="METRIC_BUCKET_UNSUPPORTED",
                message="Metric bucket duration is not supported.",
            )
        if int(bucket_start.timestamp()) % item.bucket_seconds != 0:
            raise ApiError(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                code="METRIC_BUCKET_UNALIGNED",
                message="Metric bucket is not aligned.",
            )
        now = utc_now()
        if bucket_start > now + timedelta(seconds=self.settings.metrics_max_future_skew_seconds):
            raise ApiError(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                code="METRIC_BUCKET_FUTURE",
                message="Metric bucket is too far in the future.",
            )
        if bucket_start < now - timedelta(days=self.settings.metrics_max_ingestion_age_days):
            raise ApiError(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                code="METRIC_BUCKET_TOO_OLD",
                message="Metric bucket is too old.",
            )

    def _validate_staff_filters(
        self,
        *,
        organization_id: uuid.UUID,
        camera_id: uuid.UUID | None,
        zone_id: uuid.UUID | None,
    ) -> None:
        if camera_id is not None:
            camera = self.session.scalar(
                select(Camera.id).where(
                    Camera.id == camera_id,
                    Camera.organization_id == organization_id,
                    Camera.deleted_at.is_(None),
                )
            )
            if camera is None:
                raise ApiError(
                    status_code=status.HTTP_404_NOT_FOUND,
                    code="CAMERA_NOT_FOUND",
                    message="Camera was not found.",
                )
        if zone_id is not None:
            zone = self.session.scalar(
                select(Zone).where(
                    Zone.id == zone_id,
                    Zone.organization_id == organization_id,
                    Zone.deleted_at.is_(None),
                )
            )
            if zone is None or (camera_id is not None and zone.camera_id != camera_id):
                raise ApiError(
                    status_code=status.HTTP_404_NOT_FOUND,
                    code="ZONE_NOT_FOUND",
                    message="Zone was not found.",
                )

    def _bounded_range(self, start: datetime, end: datetime) -> tuple[datetime, datetime]:
        start_utc = ensure_utc(start)
        end_utc = ensure_utc(end)
        if start_utc >= end_utc:
            raise ApiError(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                code="METRICS_RANGE_INVALID",
                message="Metrics range is invalid.",
            )
        if end_utc - start_utc > timedelta(days=self.settings.metrics_max_query_days):
            raise ApiError(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                code="METRICS_RANGE_TOO_LARGE",
                message="Metrics range is too large.",
            )
        return start_utc, end_utc

    def _range_rows(
        self,
        *,
        organization_id: uuid.UUID,
        start: datetime,
        end: datetime,
        camera_id: uuid.UUID | None,
        zone_id: uuid.UUID | None,
        metric_type: MetricType | None,
    ) -> list[MetricBucket]:
        filters = [
            MetricBucket.organization_id == organization_id,
            MetricBucket.bucket_start >= start,
            MetricBucket.bucket_start < end,
            *self._source_filters(camera_id=camera_id, zone_id=zone_id),
        ]
        if metric_type is not None:
            filters.append(MetricBucket.metric_type == metric_type)
        return list(self.session.scalars(select(MetricBucket).where(*filters)))

    @staticmethod
    def _source_filters(
        *, camera_id: uuid.UUID | None, zone_id: uuid.UUID | None
    ) -> list[ColumnElement[bool]]:
        filters: list[ColumnElement[bool]] = []
        if camera_id is not None:
            filters.append(MetricBucket.camera_id == camera_id)
        if zone_id is not None:
            filters.append(MetricBucket.zone_id == zone_id)
        return filters

    def _source_names(
        self, *, organization_id: uuid.UUID, group_by: str
    ) -> dict[uuid.UUID | None, str]:
        if group_by == "camera":
            camera_rows = self.session.execute(
                select(Camera.id, Camera.name).where(Camera.organization_id == organization_id)
            ).all()
            return {row[0]: row[1] for row in camera_rows}
        zone_rows = self.session.execute(
            select(Zone.id, Zone.name).where(Zone.organization_id == organization_id)
        ).all()
        return {row[0]: row[1] for row in zone_rows}

    def _organization_timezone(self, organization_id: uuid.UUID) -> str:
        timezone = self.session.scalar(
            select(Organization.timezone).where(Organization.id == organization_id)
        )
        return timezone or "Asia/Kolkata"

    def _mark_dirty_day(self, *, organization_id: uuid.UUID, bucket_start: datetime) -> None:
        timezone = self._organization_timezone(organization_id)
        local_date = ensure_utc(bucket_start).astimezone(ZoneInfo(timezone)).date()
        exists = self.session.scalar(
            select(MetricDirtyDay).where(
                MetricDirtyDay.organization_id == organization_id,
                MetricDirtyDay.local_date == local_date,
                MetricDirtyDay.timezone == timezone,
            )
        )
        if exists is None:
            self.session.add(
                MetricDirtyDay(
                    organization_id=organization_id,
                    local_date=local_date,
                    timezone=timezone,
                    next_attempt_at=utc_now(),
                )
            )

    def _recompute_day(self, dirty: MetricDirtyDay) -> int:
        start, end = self._local_day_bounds(dirty.local_date, dirty.timezone)
        rows = list(
            self.session.scalars(
                select(MetricBucket).where(
                    MetricBucket.organization_id == dirty.organization_id,
                    MetricBucket.bucket_start >= start,
                    MetricBucket.bucket_start < end,
                )
            )
        )
        grouped: dict[tuple[uuid.UUID, uuid.UUID | None, MetricType], list[MetricBucket]] = {}
        for row in rows:
            grouped.setdefault((row.camera_id, row.zone_id, row.metric_type), []).append(row)
        upserted = 0
        now = utc_now()
        for (camera_id, zone_id, metric_type), bucket_rows in grouped.items():
            existing = self.session.scalar(
                select(MetricDailyRollup).where(
                    MetricDailyRollup.organization_id == dirty.organization_id,
                    MetricDailyRollup.camera_id == camera_id,
                    MetricDailyRollup.zone_id == zone_id,
                    MetricDailyRollup.metric_type == metric_type,
                    MetricDailyRollup.local_date == dirty.local_date,
                    MetricDailyRollup.timezone == dirty.timezone,
                )
            )
            rollup = existing or MetricDailyRollup(
                organization_id=dirty.organization_id,
                camera_id=camera_id,
                zone_id=zone_id,
                metric_type=metric_type,
                local_date=dirty.local_date,
                timezone=dirty.timezone,
            )
            samples = sum(row.sample_count for row in bucket_rows)
            if metric_type == MetricType.OCCUPANCY:
                rollup.average_value = round(
                    sum(row.value * row.sample_count for row in bucket_rows) / samples
                )
                rollup.peak_value = max(row.maximum_value or row.value for row in bucket_rows)
                latest = max(bucket_rows, key=lambda row: row.bucket_start)
                rollup.latest_value = latest.last_value or latest.value
                rollup.total_value = None
            else:
                rollup.average_value = None
                rollup.peak_value = None
                rollup.latest_value = None
                rollup.total_value = sum(row.value for row in bucket_rows)
            rollup.sample_count = samples
            rollup.bucket_count = len(bucket_rows)
            rollup.first_bucket_start = min(row.bucket_start for row in bucket_rows)
            rollup.last_bucket_start = max(row.bucket_start for row in bucket_rows)
            rollup.generated_at = now
            self.session.add(rollup)
            upserted += 1
        for row in rows:
            row.rolled_up_at = now
        return upserted

    def _delete_expired_raw(self, now: datetime) -> int:
        cutoff = now - timedelta(days=self.settings.metrics_raw_retention_days)
        result: Any = self.session.execute(
            delete(MetricBucket)
            .where(
                MetricBucket.bucket_start < cutoff,
                MetricBucket.rolled_up_at.is_not(None),
            )
            .execution_options(synchronize_session=False)
        )
        return int(result.rowcount or 0)

    def _delete_expired_rollups(self, now: datetime) -> int:
        cutoff = (now - timedelta(days=self.settings.metrics_daily_retention_days)).date()
        result: Any = self.session.execute(
            delete(MetricDailyRollup)
            .where(MetricDailyRollup.local_date < cutoff)
            .execution_options(synchronize_session=False)
        )
        return int(result.rowcount or 0)

    @staticmethod
    def _payload_hash(item: EdgeMetricItem) -> str:
        payload = item.model_dump(mode="json")
        encoded = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode()
        return hashlib.sha256(encoded).hexdigest()

    def _logical_duplicate(
        self, *, device: EdgeDevice, item: EdgeMetricItem
    ) -> MetricBucket | None:
        return self.session.scalar(
            select(MetricBucket).where(
                MetricBucket.edge_device_id == device.id,
                MetricBucket.logical_key == self._logical_key(item),
            )
        )

    @staticmethod
    def _logical_key(item: EdgeMetricItem) -> str:
        zone_id = "none" if item.zone_id is None else str(item.zone_id)
        return ":".join(
            [
                str(item.camera_id),
                zone_id,
                item.metric_type,
                ensure_utc(item.bucket_start).isoformat(),
                str(item.bucket_seconds),
            ]
        )

    @staticmethod
    def _local_day_bounds(local_date: date, timezone: str) -> tuple[datetime, datetime]:
        zone = ZoneInfo(timezone)
        start_local = datetime.combine(local_date, time.min, tzinfo=zone)
        end_local = start_local + timedelta(days=1)
        return start_local.astimezone(UTC), end_local.astimezone(UTC)
