from __future__ import annotations

import uuid
from collections import Counter

from fastapi import status
from sqlalchemy import select

from app.api.errors import ApiError
from app.api.schemas.model_registry import (
    EventFeedbackRequest,
    EventFeedbackResponse,
    ModelDashboardItem,
    ModelDashboardResponse,
    PerformanceReportRequest,
    PerformanceReportResponse,
)
from app.db.enums import (
    EventDataOrigin,
    EventFeedbackCategory,
    ModelPerformanceSource,
    ModelRolloutMode,
)
from app.db.models import (
    Camera,
    EdgeDevice,
    Event,
    EventFeedback,
    ModelDeploymentAssignment,
    ModelPerformanceReport,
    ModelRegistryEntry,
)
from app.services.audit import AuditService
from app.services.model_registry import ModelRegistryService


class ModelPerformanceService(ModelRegistryService):
    def record_performance(
        self,
        *,
        organization_id: uuid.UUID,
        payload: PerformanceReportRequest,
        edge_device: EdgeDevice | None = None,
        actor_user_id: uuid.UUID | None = None,
        ip_address: str | None = None,
    ) -> ModelPerformanceReport:
        existing = self.session.scalar(
            select(ModelPerformanceReport).where(
                ModelPerformanceReport.organization_id == organization_id,
                ModelPerformanceReport.source_report_id == payload.source_report_id,
            )
        )
        if existing is not None:
            return existing
        model = self.get_model(organization_id=organization_id, model_id=payload.model_id)
        comparison = (
            None
            if payload.comparison_model_id is None
            else self.get_model(
                organization_id=organization_id, model_id=payload.comparison_model_id
            )
        )
        assignment = (
            None
            if payload.assignment_id is None
            else self._get_assignment(
                organization_id=organization_id, assignment_id=payload.assignment_id
            )
        )
        if assignment is not None and assignment.model_id != model.id:
            raise ApiError(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                code="MODEL_REPORT_ASSIGNMENT_MISMATCH",
                message="Performance report model does not match its assignment.",
            )
        if edge_device is not None and payload.source == "evaluation":
            raise ApiError(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                code="EDGE_EVALUATION_REPORT_FORBIDDEN",
                message="Evaluation evidence must be submitted by an authorized staff user.",
            )
        if assignment is not None and payload.source in {"shadow", "canary"}:
            expected_mode = ModelRolloutMode(payload.source)
            if assignment.rollout_mode != expected_mode:
                raise ApiError(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    code="MODEL_REPORT_ROLLOUT_MISMATCH",
                    message="Performance report source does not match its rollout assignment.",
                )
        camera = None
        if payload.camera_id is not None:
            camera = self.session.scalar(
                select(Camera).where(
                    Camera.id == payload.camera_id, Camera.organization_id == organization_id
                )
            )
            if camera is None or (
                edge_device is not None and camera.edge_device_id != edge_device.id
            ):
                raise ApiError(
                    status_code=status.HTTP_404_NOT_FOUND,
                    code="CAMERA_NOT_FOUND",
                    message="Camera was not found.",
                )
        if (
            edge_device is not None
            and assignment is not None
            and not self._assignment_effective_for_device(
                assignment=assignment, device=edge_device, camera=camera
            )
        ):
            raise ApiError(
                status_code=status.HTTP_403_FORBIDDEN,
                code="MODEL_ASSIGNMENT_NOT_EFFECTIVE",
                message="Model assignment is not effective for this Edge device.",
            )
        report = ModelPerformanceReport(
            organization_id=organization_id,
            source_report_id=payload.source_report_id,
            model_id=model.id,
            comparison_model_id=comparison.id if comparison else None,
            assignment_id=assignment.id if assignment else None,
            camera_id=camera.id if camera else None,
            edge_device_id=edge_device.id if edge_device else None,
            source=ModelPerformanceSource(payload.source),
            window_start=payload.window_start,
            window_end=payload.window_end,
            labelled_sample_count=payload.labelled_sample_count,
            camera_count=payload.camera_count,
            camera_hours=payload.camera_hours,
            precision=payload.precision,
            recall=payload.recall,
            count_mae=payload.count_mae,
            false_alerts_per_camera_hour=payload.false_alerts_per_camera_hour,
            event_delay_ms=payload.event_delay_ms,
            inference_latency_ms=payload.inference_latency_ms,
            hardware=payload.hardware,
            feedback_distribution=payload.feedback_distribution,
            regression_metrics=payload.regression_metrics,
        )
        self.session.add(report)
        AuditService.record(
            self.session,
            organization_id=organization_id,
            user_id=actor_user_id,
            actor_type="edge_device" if edge_device is not None else "user",
            action="model_performance_report_recorded",
            entity_type="model_performance_report",
            entity_id=report.id,
            ip_address=ip_address,
            metadata={
                "source_report_id": report.source_report_id,
                "model_id": str(report.model_id),
                "comparison_model_id": (
                    str(report.comparison_model_id) if report.comparison_model_id else None
                ),
                "assignment_id": str(report.assignment_id) if report.assignment_id else None,
                "edge_device_id": str(edge_device.id) if edge_device else None,
            },
        )
        self.session.commit()
        return report

    def list_performance(self, *, organization_id: uuid.UUID) -> list[ModelPerformanceReport]:
        return list(
            self.session.scalars(
                select(ModelPerformanceReport)
                .where(ModelPerformanceReport.organization_id == organization_id)
                .order_by(ModelPerformanceReport.window_end.desc())
            )
        )

    def record_feedback(
        self,
        *,
        organization_id: uuid.UUID,
        user_id: uuid.UUID,
        event_id: uuid.UUID,
        payload: EventFeedbackRequest,
        ip_address: str | None,
    ) -> EventFeedback:
        event = self.session.scalar(
            select(Event).where(Event.id == event_id, Event.organization_id == organization_id)
        )
        if event is None:
            raise ApiError(
                status_code=status.HTTP_404_NOT_FOUND,
                code="EVENT_NOT_FOUND",
                message="Event was not found.",
            )
        model_id = self._metadata_uuid(event.event_metadata, "model_id")
        assignment_id = self._metadata_uuid(event.event_metadata, "model_assignment_id")
        model = (
            None
            if model_id is None
            else self.session.scalar(
                select(ModelRegistryEntry).where(
                    ModelRegistryEntry.id == model_id,
                    ModelRegistryEntry.organization_id == organization_id,
                )
            )
        )
        assignment = (
            None
            if assignment_id is None
            else self.session.scalar(
                select(ModelDeploymentAssignment).where(
                    ModelDeploymentAssignment.id == assignment_id,
                    ModelDeploymentAssignment.organization_id == organization_id,
                )
            )
        )
        if assignment is not None:
            model = self.get_model(
                organization_id=organization_id,
                model_id=assignment.model_id,
            )
        feedback = self.session.scalar(
            select(EventFeedback).where(
                EventFeedback.organization_id == organization_id,
                EventFeedback.event_id == event.id,
                EventFeedback.user_id == user_id,
            )
        )
        if feedback is None:
            feedback = EventFeedback(
                organization_id=organization_id,
                event_id=event.id,
                user_id=user_id,
                model_id=model.id if model else None,
                assignment_id=assignment.id if assignment else None,
                category=EventFeedbackCategory(payload.category),
            )
            self.session.add(feedback)
        else:
            feedback.category = EventFeedbackCategory(payload.category)
            feedback.model_id = model.id if model else None
            feedback.assignment_id = assignment.id if assignment else None
        AuditService.record(
            self.session,
            organization_id=organization_id,
            user_id=user_id,
            actor_type="user",
            action="event_model_feedback_recorded",
            entity_type="event",
            entity_id=event.id,
            ip_address=ip_address,
            metadata={
                "category": payload.category,
                "model_id": str(feedback.model_id) if feedback.model_id else None,
            },
        )
        self.session.commit()
        return feedback

    def dashboard(self, *, organization_id: uuid.UUID) -> ModelDashboardResponse:
        models = self.list_models(organization_id=organization_id)
        reports = self.list_performance(organization_id=organization_id)
        assignments = self.list_assignments(organization_id=organization_id)
        latest = {report.model_id: report for report in reversed(reports)}
        feedback_counts: dict[uuid.UUID, Counter[str]] = {}
        for feedback in self.session.scalars(
            select(EventFeedback)
            .join(Event, Event.id == EventFeedback.event_id)
            .where(
                EventFeedback.organization_id == organization_id,
                EventFeedback.model_id.is_not(None),
                Event.data_origin == EventDataOrigin.LIVE,
            )
        ):
            if feedback.model_id is not None:
                feedback_counts.setdefault(feedback.model_id, Counter())[
                    feedback.category.value
                ] += 1
        cameras = list(
            self.session.scalars(
                select(Camera).where(
                    Camera.organization_id == organization_id, Camera.deleted_at.is_(None)
                )
            )
        )
        camera_counts: Counter[uuid.UUID] = Counter()
        for camera in cameras:
            model_ids = {item.model_id for item in self.effective_assignments(camera)}
            for model_id in model_ids:
                camera_counts[model_id] += 1
        items = [
            ModelDashboardItem(
                model=self.model_response(model),
                latest_report=self.performance_response(latest[model.id])
                if model.id in latest
                else None,
                feedback_distribution=dict(feedback_counts.get(model.id, Counter())),
                regressions=latest[model.id].regression_metrics if model.id in latest else None,
                active_camera_count=camera_counts[model.id],
            )
            for model in models
        ]
        return ModelDashboardResponse(
            models=items,
            assignments=[self.assignment_response(item) for item in assignments],
            measured_report_count=len(reports),
            unmeasured_notice=(
                "Metrics are shown only when labelled evaluation or Edge aggregate reports exist."
            ),
        )

    @staticmethod
    def performance_response(item: ModelPerformanceReport) -> PerformanceReportResponse:
        return PerformanceReportResponse(
            id=item.id,
            organization_id=item.organization_id,
            edge_device_id=item.edge_device_id,
            source_report_id=item.source_report_id,
            model_id=item.model_id,
            comparison_model_id=item.comparison_model_id,
            assignment_id=item.assignment_id,
            camera_id=item.camera_id,
            source=item.source.value,
            window_start=item.window_start,
            window_end=item.window_end,
            labelled_sample_count=item.labelled_sample_count,
            camera_count=item.camera_count,
            camera_hours=item.camera_hours,
            precision=item.precision,
            recall=item.recall,
            count_mae=item.count_mae,
            false_alerts_per_camera_hour=item.false_alerts_per_camera_hour,
            event_delay_ms=item.event_delay_ms,
            inference_latency_ms=item.inference_latency_ms,
            hardware=item.hardware,
            feedback_distribution=item.feedback_distribution,
            regression_metrics=item.regression_metrics,
            created_at=item.created_at,
            updated_at=item.updated_at,
        )

    @staticmethod
    def feedback_response(item: EventFeedback) -> EventFeedbackResponse:
        return EventFeedbackResponse(
            id=item.id,
            event_id=item.event_id,
            user_id=item.user_id,
            model_id=item.model_id,
            assignment_id=item.assignment_id,
            category=item.category.value,
            created_at=item.created_at,
        )

    def _assignment_effective_for_device(
        self,
        *,
        assignment: ModelDeploymentAssignment,
        device: EdgeDevice,
        camera: Camera | None,
    ) -> bool:
        cameras = (
            [camera]
            if camera is not None
            else list(
                self.session.scalars(
                    select(Camera).where(
                        Camera.organization_id == device.organization_id,
                        Camera.edge_device_id == device.id,
                        Camera.deleted_at.is_(None),
                    )
                )
            )
        )
        return any(
            assignment.id in {item.id for item in self.effective_assignments(item_camera)}
            for item_camera in cameras
        )

    @staticmethod
    def _metadata_uuid(metadata: dict[str, object] | None, key: str) -> uuid.UUID | None:
        value = None if metadata is None else metadata.get(key)
        try:
            return uuid.UUID(str(value)) if value else None
        except ValueError:
            return None
