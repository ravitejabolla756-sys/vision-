from __future__ import annotations

import uuid
from collections import Counter
from collections.abc import Callable
from datetime import UTC, datetime, time, timedelta
from statistics import fmean
from typing import TypeVar

from fastapi import status
from sqlalchemy import distinct, func, or_, select
from sqlalchemy.orm import Session

from app.api.errors import ApiError
from app.api.schemas.pilot import FounderMetricsResponse, PilotHealth, PilotUsageMetrics
from app.core.config import Settings
from app.db.enums import (
    CameraStatus,
    EventDataOrigin,
    EventFeedbackCategory,
    EventStatus,
    PilotConversionState,
    PilotStatus,
)
from app.db.models import (
    AuditLog,
    Camera,
    CameraHealthReport,
    EdgeHeartbeatSample,
    Event,
    EventAction,
    EventFeedback,
    ModelPerformanceReport,
    Organization,
    PilotCamera,
    PilotMissedEventFeedback,
    PilotOperatorActivity,
    PilotWorkspace,
)

SampleT = TypeVar("SampleT")


def utc_now() -> datetime:
    return datetime.now(UTC)


def aware_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


class PilotMetricsService:
    def __init__(self, *, session: Session, settings: Settings) -> None:
        self.session = session
        self.settings = settings

    def resolve_range(
        self,
        workspace: PilotWorkspace,
        *,
        range_start: datetime | None,
        range_end: datetime | None,
    ) -> tuple[datetime, datetime]:
        pilot_start = datetime.combine(workspace.start_date, time.min, tzinfo=UTC)
        pilot_end = datetime.combine(workspace.end_date + timedelta(days=1), time.min, tzinfo=UTC)
        start = aware_utc(range_start) if range_start is not None else pilot_start
        end = aware_utc(range_end) if range_end is not None else min(pilot_end, utc_now())
        start = max(start, pilot_start)
        end = min(end, pilot_end)
        if end <= start:
            raise ApiError(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                code="PILOT_DATE_RANGE_INVALID",
                message="The pilot date range is empty or invalid.",
            )
        if end - start > timedelta(days=366):
            raise ApiError(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                code="PILOT_DATE_RANGE_TOO_LARGE",
                message="Pilot metric queries cannot exceed 366 days.",
            )
        return start, end

    def usage(
        self,
        *,
        workspace: PilotWorkspace,
        range_start: datetime,
        range_end: datetime,
    ) -> PilotUsageMetrics:
        camera_ids = [link.camera_id for link in workspace.camera_links]
        camera_count = len(camera_ids)
        reports = list(
            self.session.scalars(
                select(CameraHealthReport)
                .where(
                    CameraHealthReport.organization_id == workspace.organization_id,
                    CameraHealthReport.camera_id.in_(camera_ids),
                    CameraHealthReport.received_at
                    >= range_start
                    - timedelta(seconds=self.settings.camera_offline_threshold_seconds),
                    CameraHealthReport.received_at < range_end,
                )
                .order_by(CameraHealthReport.camera_id, CameraHealthReport.received_at)
            )
        )
        reports_by_camera: dict[uuid.UUID, list[CameraHealthReport]] = {
            camera_id: [] for camera_id in camera_ids
        }
        for report in reports:
            reports_by_camera.setdefault(report.camera_id, []).append(report)
        max_camera_gap = timedelta(seconds=self.settings.camera_offline_threshold_seconds)
        online_seconds = sum(
            self._covered_seconds(
                samples,
                range_start=range_start,
                range_end=range_end,
                max_gap=max_camera_gap,
                at=lambda item: item.received_at,
                included=lambda item: item.status in {CameraStatus.ONLINE, CameraStatus.DEGRADED},
            )
            for samples in reports_by_camera.values()
        )
        processing_seconds = sum(
            self._covered_seconds(
                samples,
                range_start=range_start,
                range_end=range_end,
                max_gap=max_camera_gap,
                at=lambda item: item.received_at,
                included=lambda item: (
                    item.status in {CameraStatus.ONLINE, CameraStatus.DEGRADED}
                    and item.observed_fps is not None
                    and item.observed_fps > 0
                ),
            )
            for samples in reports_by_camera.values()
        )
        has_camera_observations = bool(reports)
        denominator = max(0.0, (range_end - range_start).total_seconds() * camera_count)
        camera_uptime = (
            round(online_seconds / denominator * 100, 2)
            if has_camera_observations and denominator > 0
            else None
        )
        processing_hours = round(processing_seconds / 3600, 3) if has_camera_observations else None
        connected = self._connected_cameras(workspace, at=range_end)

        heartbeat_samples = list(
            self.session.scalars(
                select(EdgeHeartbeatSample)
                .where(
                    EdgeHeartbeatSample.organization_id == workspace.organization_id,
                    EdgeHeartbeatSample.edge_device_id == workspace.edge_device_id,
                    EdgeHeartbeatSample.received_at
                    >= range_start
                    - timedelta(seconds=self.settings.edge_offline_threshold_seconds),
                    EdgeHeartbeatSample.received_at < range_end,
                )
                .order_by(EdgeHeartbeatSample.received_at)
            )
        )
        edge_seconds = self._covered_seconds(
            heartbeat_samples,
            range_start=range_start,
            range_end=range_end,
            max_gap=timedelta(seconds=self.settings.edge_offline_threshold_seconds),
            at=lambda item: item.received_at,
            included=lambda item: item.health_status in {"healthy", "degraded"},
        )
        edge_uptime = (
            round(edge_seconds / (range_end - range_start).total_seconds() * 100, 2)
            if heartbeat_samples
            else None
        )

        events = list(
            self.session.scalars(
                select(Event).where(
                    Event.organization_id == workspace.organization_id,
                    Event.camera_id.in_(camera_ids),
                    Event.data_origin == EventDataOrigin.LIVE,
                    Event.occurred_at >= range_start,
                    Event.occurred_at < range_end,
                )
            )
        )
        event_ids = [event.id for event in events]
        feedback = (
            list(
                self.session.scalars(
                    select(EventFeedback).where(
                        EventFeedback.organization_id == workspace.organization_id,
                        EventFeedback.event_id.in_(event_ids),
                        EventFeedback.created_at >= range_start,
                        EventFeedback.created_at < range_end,
                    )
                )
            )
            if event_ids
            else []
        )
        action_event_ids = (
            set(
                self.session.scalars(
                    select(EventAction.event_id).where(
                        EventAction.organization_id == workspace.organization_id,
                        EventAction.event_id.in_(event_ids),
                        EventAction.created_at >= range_start,
                        EventAction.created_at < range_end,
                    )
                )
            )
            if event_ids
            else set()
        )
        feedback_event_ids = {item.event_id for item in feedback}
        correct_ids = {
            item.event_id for item in feedback if item.category == EventFeedbackCategory.CORRECT
        }
        wrong_count_ids = {
            item.event_id for item in feedback if item.category == EventFeedbackCategory.WRONG_COUNT
        }
        false_positive_ids = {
            item.event_id
            for item in feedback
            if item.category == EventFeedbackCategory.FALSE_POSITIVE
        } | {event.id for event in events if event.status == EventStatus.FALSE_POSITIVE}
        missed_count = (
            self.session.scalar(
                select(func.count(PilotMissedEventFeedback.id)).where(
                    PilotMissedEventFeedback.organization_id == workspace.organization_id,
                    PilotMissedEventFeedback.pilot_id == workspace.id,
                    PilotMissedEventFeedback.occurred_at >= range_start,
                    PilotMissedEventFeedback.occurred_at < range_end,
                )
            )
            or 0
        )
        response_values = [
            (
                aware_utc(event.acknowledged_at)
                - aware_utc(event.cloud_received_at or event.created_at)
            ).total_seconds()
            for event in events
            if event.acknowledged_at is not None
        ]
        resolution_values = [
            (
                aware_utc(event.resolved_at)
                - aware_utc(event.cloud_received_at or event.created_at)
            ).total_seconds()
            for event in events
            if event.resolved_at is not None
        ]
        weekly_start = max(range_start.date(), (range_end - timedelta(days=7)).date())
        weekly_active = (
            self.session.scalar(
                select(func.count(distinct(PilotOperatorActivity.user_id))).where(
                    PilotOperatorActivity.organization_id == workspace.organization_id,
                    PilotOperatorActivity.pilot_id == workspace.id,
                    PilotOperatorActivity.activity_date >= weekly_start,
                    PilotOperatorActivity.activity_date <= range_end.date(),
                )
            )
            or 0
        )
        copilot_count = (
            self.session.scalar(
                select(func.count(AuditLog.id)).where(
                    AuditLog.organization_id == workspace.organization_id,
                    AuditLog.action == "generate_copilot_summary",
                    AuditLog.entity_type == "event",
                    AuditLog.entity_id.in_(event_ids),
                    AuditLog.created_at >= range_start,
                    AuditLog.created_at < range_end,
                )
            )
            if event_ids
            else 0
        ) or 0
        pack_usage = Counter[str]()
        for event in events:
            metadata = event.event_metadata or {}
            pack = metadata.get("detection_pack")
            pack_usage[str(pack) if isinstance(pack, str) else event.event_type.value] += 1
        count_mae = self._count_mae(workspace, camera_ids, range_start, range_end)
        camera_days = processing_hours / 24 if processing_hours and processing_hours > 0 else None
        false_per_camera_day = (
            round(len(false_positive_ids) / camera_days, 4) if camera_days else None
        )
        notes = [
            "Live pilot metrics exclude Demo and test-origin events.",
            (
                "Camera and Edge uptime use bounded heartbeat coverage; "
                "unobserved gaps count as downtime."
            ),
        ]
        if not has_camera_observations:
            notes.append(
                "Camera uptime and processing hours are unavailable because "
                "no health history exists."
            )
        if not heartbeat_samples:
            notes.append(
                "Edge Agent uptime is unavailable because no heartbeat samples exist in the range."
            )
        if count_mae is None:
            notes.append(
                "Count MAE is unavailable because no measured count report overlaps the range."
            )
        return PilotUsageMetrics(
            range_start=range_start,
            range_end=range_end,
            camera_count=camera_count,
            cameras_connected=connected,
            camera_uptime_percent=camera_uptime,
            processing_hours=processing_hours,
            events_detected=len(events),
            events_reviewed=len(action_event_ids | feedback_event_ids),
            correct_detections=len(correct_ids),
            false_positives=len(false_positive_ids),
            wrong_counts=len(wrong_count_ids),
            missed_event_feedback=int(missed_count),
            average_response_seconds=round(fmean(response_values), 2) if response_values else None,
            average_resolution_seconds=round(fmean(resolution_values), 2)
            if resolution_values
            else None,
            weekly_active_operators=int(weekly_active),
            copilot_summaries_generated=int(copilot_count),
            edge_agent_uptime_percent=edge_uptime,
            verified_events=len(correct_ids),
            false_alerts_per_camera_day=false_per_camera_day,
            detection_pack_usage=dict(sorted(pack_usage.items())),
            count_mae=count_mae,
            measurement_notes=notes,
        )

    def feedback_distribution(
        self, *, workspace: PilotWorkspace, range_start: datetime, range_end: datetime
    ) -> dict[str, int]:
        camera_ids = [link.camera_id for link in workspace.camera_links]
        rows = self.session.execute(
            select(EventFeedback.category, func.count(EventFeedback.id))
            .join(Event, Event.id == EventFeedback.event_id)
            .where(
                EventFeedback.organization_id == workspace.organization_id,
                Event.camera_id.in_(camera_ids),
                Event.data_origin == EventDataOrigin.LIVE,
                EventFeedback.created_at >= range_start,
                EventFeedback.created_at < range_end,
            )
            .group_by(EventFeedback.category)
        ).all()
        return {category.value: int(count) for category, count in rows}

    @staticmethod
    def health(workspace: PilotWorkspace, metrics: PilotUsageMetrics) -> PilotHealth:
        if workspace.status in {PilotStatus.COMPLETED, PilotStatus.CANCELLED}:
            return "completed"
        today = utc_now().date()
        if today < workspace.start_date or workspace.status in {
            PilotStatus.DRAFT,
            PilotStatus.SCHEDULED,
        }:
            return "scheduled"
        if not 2 <= metrics.camera_count <= 5 or not workspace.enabled_detection_packs:
            return "setup_required"
        if (
            metrics.cameras_connected == metrics.camera_count
            and metrics.camera_uptime_percent is not None
            and metrics.camera_uptime_percent >= 95
            and metrics.edge_agent_uptime_percent is not None
            and metrics.edge_agent_uptime_percent >= 95
        ):
            return "healthy"
        return "attention"

    @staticmethod
    def recommendation(metrics: PilotUsageMetrics) -> str:
        if metrics.processing_hours is None or metrics.processing_hours < 24:
            return (
                "Continue the measured pilot until at least 24 processing "
                "camera-hours are recorded."
            )
        if metrics.verified_events == 0:
            return "Complete operator review of live events before expanding the deployment."
        if metrics.false_alerts_per_camera_day is None:
            return (
                "Collect sufficient reviewed operating time to measure false alerts per camera-day."
            )
        if metrics.false_alerts_per_camera_day > 1:
            return (
                "Keep the current pilot scope and investigate false-alert "
                "causes before adding cameras."
            )
        return (
            "Review operational and commercial findings, then consider a controlled site expansion."
        )

    def founder_metrics(
        self, *, range_start: datetime, range_end: datetime
    ) -> FounderMetricsResponse:
        workspaces = list(
            self.session.scalars(
                select(PilotWorkspace).where(PilotWorkspace.status == PilotStatus.ACTIVE)
            )
        )
        processing_values: list[float] = []
        notes = ["Founder metrics aggregate recorded tenant data and exclude Demo and test events."]
        for workspace in workspaces:
            workspace.camera_links = list(
                self.session.scalars(
                    select(PilotCamera).where(PilotCamera.pilot_id == workspace.id)
                )
            )
            metrics = self.usage(workspace=workspace, range_start=range_start, range_end=range_end)
            if metrics.processing_hours is not None:
                processing_values.append(metrics.processing_hours)
        if workspaces and len(processing_values) != len(workspaces):
            notes.append(
                "Weekly processing hours exclude pilots without camera-health observations."
            )
        organization_count = (
            self.session.scalar(
                select(func.count(Organization.id)).where(Organization.deleted_at.is_(None))
            )
            or 0
        )
        active_pilot_count = len(workspaces)
        pilot_camera_ids = list(
            self.session.scalars(
                select(PilotCamera.camera_id)
                .join(PilotWorkspace, PilotWorkspace.id == PilotCamera.pilot_id)
                .where(PilotWorkspace.status == PilotStatus.ACTIVE)
            )
        )
        connected = 0
        cutoff = range_end - timedelta(seconds=self.settings.camera_offline_threshold_seconds)
        if pilot_camera_ids:
            connected = (
                self.session.scalar(
                    select(func.count(Camera.id)).where(
                        Camera.id.in_(pilot_camera_ids),
                        Camera.enabled.is_(True),
                        Camera.last_health_report_at >= cutoff,
                        Camera.status.in_({CameraStatus.ONLINE, CameraStatus.DEGRADED}),
                    )
                )
                or 0
            )
        weekly_active = (
            self.session.scalar(
                select(func.count(distinct(PilotOperatorActivity.user_id)))
                .join(PilotWorkspace, PilotWorkspace.id == PilotOperatorActivity.pilot_id)
                .where(
                    PilotWorkspace.status == PilotStatus.ACTIVE,
                    PilotOperatorActivity.activity_date >= range_start.date(),
                    PilotOperatorActivity.activity_date <= range_end.date(),
                )
            )
            or 0
        )
        event_filter = (
            Event.data_origin == EventDataOrigin.LIVE,
            Event.occurred_at >= range_start,
            Event.camera_id.in_(pilot_camera_ids),
            Event.occurred_at < range_end,
        )
        verified = (
            self.session.scalar(
                select(func.count(distinct(EventFeedback.event_id)))
                .join(Event, Event.id == EventFeedback.event_id)
                .where(EventFeedback.category == EventFeedbackCategory.CORRECT, *event_filter)
            )
            or 0
        )
        false_alerts = (
            self.session.scalar(
                select(func.count(distinct(Event.id))).where(
                    *event_filter,
                    or_(
                        Event.status == EventStatus.FALSE_POSITIVE,
                        Event.id.in_(
                            select(EventFeedback.event_id).where(
                                EventFeedback.category == EventFeedbackCategory.FALSE_POSITIVE
                            )
                        ),
                    ),
                )
            )
            or 0
        )
        conversion_rows = self.session.execute(
            select(PilotWorkspace.conversion_state, func.count(PilotWorkspace.id)).group_by(
                PilotWorkspace.conversion_state
            )
        ).all()
        distribution = {state.value: 0 for state in PilotConversionState}
        distribution.update({state.value: int(count) for state, count in conversion_rows})
        return FounderMetricsResponse(
            range_start=range_start,
            range_end=range_end,
            organizations=int(organization_count),
            active_pilots=active_pilot_count,
            cameras_connected=int(connected),
            weekly_processing_hours=(
                round(sum(processing_values), 3) if processing_values else None
            ),
            weekly_active_users=int(weekly_active),
            verified_events=int(verified),
            false_alerts=int(false_alerts),
            pilot_conversion_state=distribution,
            measurement_notes=notes,
        )

    def _connected_cameras(self, workspace: PilotWorkspace, *, at: datetime) -> int:
        cutoff = at - timedelta(seconds=self.settings.camera_offline_threshold_seconds)
        return sum(
            link.camera.enabled
            and link.camera.last_health_report_at is not None
            and aware_utc(link.camera.last_health_report_at) >= cutoff
            and link.camera.status in {CameraStatus.ONLINE, CameraStatus.DEGRADED}
            for link in workspace.camera_links
        )

    def _count_mae(
        self,
        workspace: PilotWorkspace,
        camera_ids: list[uuid.UUID],
        range_start: datetime,
        range_end: datetime,
    ) -> float | None:
        rows = list(
            self.session.scalars(
                select(ModelPerformanceReport).where(
                    ModelPerformanceReport.organization_id == workspace.organization_id,
                    or_(
                        ModelPerformanceReport.camera_id.in_(camera_ids),
                        ModelPerformanceReport.camera_id.is_(None),
                    ),
                    ModelPerformanceReport.window_end > range_start,
                    ModelPerformanceReport.window_start < range_end,
                    ModelPerformanceReport.count_mae.is_not(None),
                )
            )
        )
        values = [row.count_mae for row in rows if row.count_mae is not None]
        return round(fmean(values), 4) if values else None

    @staticmethod
    def _covered_seconds(
        samples: list[SampleT],
        *,
        range_start: datetime,
        range_end: datetime,
        max_gap: timedelta,
        at: Callable[[SampleT], datetime],
        included: Callable[[SampleT], bool],
    ) -> float:
        total = 0.0
        for index, sample in enumerate(samples):
            sample_at = aware_utc(at(sample))
            if sample_at >= range_end or not included(sample):
                continue
            next_at = aware_utc(at(samples[index + 1])) if index + 1 < len(samples) else range_end
            interval_start = max(range_start, sample_at)
            interval_end = min(range_end, next_at, sample_at + max_gap)
            if interval_end > interval_start:
                total += (interval_end - interval_start).total_seconds()
        return total
