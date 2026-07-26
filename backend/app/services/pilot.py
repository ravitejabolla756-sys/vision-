from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import NoReturn, cast

from fastapi import status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.api.errors import ApiError
from app.api.schemas.pilot import (
    DemoSessionResponse,
    MissedEventFeedbackRequest,
    MissedEventFeedbackResponse,
    OnboardingAttestationRequest,
    OnboardingStep,
    PilotCameraSummary,
    PilotHardwareProfile,
    PilotNotificationPolicy,
    PilotOnboardingResponse,
    PilotOperatorSummary,
    PilotRetentionPolicy,
    PilotWorkspaceResponse,
    PilotWorkspaceUpsertRequest,
)
from app.core.config import Settings
from app.db.enums import (
    CameraStatus,
    DemoSessionStatus,
    EventDataOrigin,
    EventFeedbackCategory,
    EventStatus,
    PairingStatus,
    PilotConversionState,
    PilotStatus,
    UserStatus,
)
from app.db.models import (
    AlertRule,
    AuditLog,
    Camera,
    CameraHealthReport,
    DemoSession,
    EdgeDevice,
    Event,
    EventFeedback,
    PilotCamera,
    PilotMissedEventFeedback,
    PilotOperator,
    PilotOperatorActivity,
    PilotWorkspace,
    Site,
    User,
    Zone,
)
from app.services.audit import AuditService


def utc_now() -> datetime:
    return datetime.now(UTC)


class PilotService:
    def __init__(self, *, session: Session, settings: Settings) -> None:
        self.session = session
        self.settings = settings

    def get_workspace(self, *, organization_id: uuid.UUID) -> PilotWorkspace:
        workspace = self.session.scalar(
            select(PilotWorkspace)
            .where(PilotWorkspace.organization_id == organization_id)
            .options(
                selectinload(PilotWorkspace.site),
                selectinload(PilotWorkspace.edge_device),
                selectinload(PilotWorkspace.camera_links).selectinload(PilotCamera.camera),
                selectinload(PilotWorkspace.operator_links).selectinload(PilotOperator.user),
            )
        )
        if workspace is None:
            raise ApiError(
                status_code=status.HTTP_404_NOT_FOUND,
                code="PILOT_WORKSPACE_NOT_FOUND",
                message="Pilot workspace was not found.",
            )
        return workspace

    def upsert_workspace(
        self,
        *,
        organization_id: uuid.UUID,
        user_id: uuid.UUID,
        payload: PilotWorkspaceUpsertRequest,
        ip_address: str | None,
    ) -> PilotWorkspace:
        site = self._site(organization_id, payload.site_id)
        edge = self._edge(organization_id, payload.edge_device_id)
        cameras = self._cameras(
            organization_id=organization_id,
            site_id=site.id,
            edge_device_id=edge.id,
            camera_ids=payload.camera_ids,
        )
        operators = self._operators(organization_id, payload.responsible_operator_ids)
        workspace = self.session.scalar(
            select(PilotWorkspace).where(PilotWorkspace.organization_id == organization_id)
        )
        created = workspace is None
        if workspace is None:
            workspace = PilotWorkspace(
                organization_id=organization_id,
                created_by_user_id=user_id,
                updated_by_user_id=user_id,
                name=payload.name,
                site_id=site.id,
                edge_device_id=edge.id,
                status=PilotStatus(payload.status),
                conversion_state=PilotConversionState(payload.conversion_state),
                start_date=payload.start_date,
                end_date=payload.end_date,
                enabled_detection_packs=payload.enabled_detection_packs,
                retention_policy=payload.retention_policy.model_dump(mode="json"),
                notification_policy=payload.notification_policy.model_dump(mode="json"),
                hardware_profile=payload.hardware_profile.model_dump(mode="json"),
                known_limitations=payload.known_limitations,
            )
            self.session.add(workspace)
            self.session.flush()
        else:
            workspace.name = payload.name
            workspace.site_id = site.id
            workspace.edge_device_id = edge.id
            workspace.status = PilotStatus(payload.status)
            workspace.conversion_state = PilotConversionState(payload.conversion_state)
            workspace.start_date = payload.start_date
            workspace.end_date = payload.end_date
            workspace.enabled_detection_packs = payload.enabled_detection_packs
            workspace.retention_policy = payload.retention_policy.model_dump(mode="json")
            workspace.notification_policy = payload.notification_policy.model_dump(mode="json")
            workspace.hardware_profile = payload.hardware_profile.model_dump(mode="json")
            workspace.known_limitations = payload.known_limitations
            workspace.updated_by_user_id = user_id
            workspace.camera_links.clear()
            workspace.operator_links.clear()
            self.session.flush()
        workspace.camera_links.extend(
            PilotCamera(
                organization_id=organization_id,
                pilot_id=workspace.id,
                camera_id=camera.id,
            )
            for camera in cameras
        )
        workspace.operator_links.extend(
            PilotOperator(
                organization_id=organization_id,
                pilot_id=workspace.id,
                user_id=operator.id,
            )
            for operator in operators
        )
        AuditService.record(
            self.session,
            organization_id=organization_id,
            user_id=user_id,
            actor_type="user",
            action="pilot_workspace_created" if created else "pilot_workspace_updated",
            entity_type="pilot_workspace",
            entity_id=workspace.id,
            ip_address=ip_address,
            metadata={
                "camera_count": len(cameras),
                "operator_count": len(operators),
                "detection_packs": payload.enabled_detection_packs,
                "status": payload.status,
            },
        )
        try:
            self.session.commit()
        except IntegrityError as exc:
            self.session.rollback()
            raise ApiError(
                status_code=status.HTTP_409_CONFLICT,
                code="PILOT_WORKSPACE_CONFLICT",
                message="Pilot workspace configuration conflicts with existing data.",
            ) from exc
        return self.get_workspace(organization_id=organization_id)

    def record_activity(
        self, *, organization_id: uuid.UUID, user_id: uuid.UUID
    ) -> PilotOperatorActivity | None:
        workspace = self.get_workspace(organization_id=organization_id)
        if user_id not in {link.user_id for link in workspace.operator_links}:
            return None
        today = utc_now().date()
        activity = self.session.scalar(
            select(PilotOperatorActivity).where(
                PilotOperatorActivity.organization_id == organization_id,
                PilotOperatorActivity.pilot_id == workspace.id,
                PilotOperatorActivity.user_id == user_id,
                PilotOperatorActivity.activity_date == today,
            )
        )
        now = utc_now()
        if activity is None:
            activity = PilotOperatorActivity(
                organization_id=organization_id,
                pilot_id=workspace.id,
                user_id=user_id,
                activity_date=today,
                first_seen_at=now,
                last_seen_at=now,
            )
            self.session.add(activity)
        else:
            activity.last_seen_at = now
        self.session.commit()
        return activity

    def record_missed_event(
        self,
        *,
        organization_id: uuid.UUID,
        user_id: uuid.UUID,
        payload: MissedEventFeedbackRequest,
        ip_address: str | None,
    ) -> PilotMissedEventFeedback:
        workspace = self.get_workspace(organization_id=organization_id)
        camera_ids = {link.camera_id for link in workspace.camera_links}
        if payload.camera_id not in camera_ids:
            self._not_found("CAMERA_NOT_FOUND", "Camera was not found.")
        if payload.detection_pack not in workspace.enabled_detection_packs:
            raise ApiError(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                code="DETECTION_PACK_NOT_ENABLED",
                message="Detection pack is not enabled for this pilot.",
            )
        item = PilotMissedEventFeedback(
            organization_id=organization_id,
            pilot_id=workspace.id,
            camera_id=payload.camera_id,
            reported_by_user_id=user_id,
            detection_pack=payload.detection_pack,
            occurred_at=payload.occurred_at,
            context_code=payload.context_code,
        )
        self.session.add(item)
        AuditService.record(
            self.session,
            organization_id=organization_id,
            user_id=user_id,
            actor_type="user",
            action="pilot_missed_event_reported",
            entity_type="pilot_missed_event_feedback",
            entity_id=item.id,
            ip_address=ip_address,
            metadata={
                "camera_id": str(payload.camera_id),
                "detection_pack": payload.detection_pack,
            },
        )
        self.session.commit()
        return item

    def onboarding(self, *, organization_id: uuid.UUID) -> PilotOnboardingResponse:
        workspace = self.get_workspace(organization_id=organization_id)
        camera_ids = [link.camera_id for link in workspace.camera_links]
        attestations = set(
            self.session.scalars(
                select(AuditLog.action).where(
                    AuditLog.organization_id == organization_id,
                    AuditLog.entity_type == "pilot_workspace",
                    AuditLog.entity_id == workspace.id,
                    AuditLog.action.in_(
                        {"pilot_credentials_local_attested", "pilot_stream_test_attested"}
                    ),
                )
            )
        )
        has_health = (
            self.session.scalar(
                select(CameraHealthReport.id).where(
                    CameraHealthReport.organization_id == organization_id,
                    CameraHealthReport.camera_id.in_(camera_ids),
                    CameraHealthReport.status.in_({CameraStatus.ONLINE, CameraStatus.DEGRADED}),
                )
            )
            is not None
        )
        has_zone = (
            self.session.scalar(
                select(Zone.id).where(
                    Zone.organization_id == organization_id,
                    Zone.camera_id.in_(camera_ids),
                    Zone.deleted_at.is_(None),
                )
            )
            is not None
        )
        has_rule = (
            self.session.scalar(
                select(AlertRule.id).where(
                    AlertRule.organization_id == organization_id,
                    AlertRule.enabled.is_(True),
                )
            )
            is not None
        )
        has_verified = (
            self.session.scalar(
                select(EventFeedback.id)
                .join(Event, Event.id == EventFeedback.event_id)
                .where(
                    EventFeedback.organization_id == organization_id,
                    EventFeedback.category == EventFeedbackCategory.CORRECT,
                    Event.camera_id.in_(camera_ids),
                    Event.data_origin == EventDataOrigin.LIVE,
                )
            )
            is not None
        )
        credentials_attested = "pilot_credentials_local_attested" in attestations
        stream_attested = "pilot_stream_test_attested" in attestations
        steps = [
            self._step(
                "organization", "Organization created", True, "derived", "Organization exists."
            ),
            self._step("site", "Site created", True, "derived", "Pilot site is selected."),
            self._step(
                "edge_agent",
                "Edge Agent paired",
                workspace.edge_device.pairing_status == PairingStatus.PAIRED,
                "derived",
                "Pair one Edge Agent and keep its credential on the device.",
            ),
            self._step(
                "camera_metadata",
                "Add 2-5 cameras",
                2 <= len(camera_ids) <= 5,
                "derived",
                "Register safe camera metadata for the pilot site.",
            ),
            self._step(
                "credentials_local",
                "Store credentials locally",
                credentials_attested,
                "attested",
                "Confirm credentials were stored only on the Edge Agent.",
            ),
            self._step(
                "stream_test",
                "Test camera streams",
                has_health or stream_attested,
                "derived" if has_health else "attested",
                "Run a local stream test for every camera.",
            ),
            self._step(
                "zones", "Configure zones", has_zone, "derived", "Add normalized camera zones."
            ),
            self._step(
                "detection_pack",
                "Enable detection packs",
                bool(workspace.enabled_detection_packs),
                "derived",
                "Enable only approved detection packs.",
            ),
            self._step(
                "alert_rule",
                "Configure an alert rule",
                has_rule,
                "derived",
                "Create and test at least one notification rule.",
            ),
            self._step(
                "first_verified_event",
                "Verify the first live event",
                has_verified,
                "derived",
                "Review a live event and mark it correct.",
            ),
        ]
        completed = sum(step.complete for step in steps)
        return PilotOnboardingResponse(
            steps=steps,
            completed_steps=completed,
            total_steps=len(steps),
            ready_for_live_pilot=completed == len(steps),
        )

    def attest_onboarding(
        self,
        *,
        organization_id: uuid.UUID,
        user_id: uuid.UUID,
        payload: OnboardingAttestationRequest,
        ip_address: str | None,
    ) -> None:
        workspace = self.get_workspace(organization_id=organization_id)
        action = {
            "credentials_local": "pilot_credentials_local_attested",
            "stream_test": "pilot_stream_test_attested",
        }[payload.step]
        AuditService.record(
            self.session,
            organization_id=organization_id,
            user_id=user_id,
            actor_type="user",
            action=action,
            entity_type="pilot_workspace",
            entity_id=workspace.id,
            ip_address=ip_address,
        )
        self.session.commit()

    def create_demo_session(
        self,
        *,
        organization_id: uuid.UUID,
        user_id: uuid.UUID,
        approved_asset_id: str,
        camera_id: uuid.UUID,
        ip_address: str | None,
    ) -> DemoSession:
        if approved_asset_id not in self.settings.approved_demo_asset_ids:
            raise ApiError(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                code="DEMO_ASSET_NOT_APPROVED",
                message="Demo asset is not approved for this environment.",
            )
        workspace = self.get_workspace(organization_id=organization_id)
        if camera_id not in {link.camera_id for link in workspace.camera_links}:
            self._not_found("CAMERA_NOT_FOUND", "Camera was not found.")
        active = self.session.scalar(
            select(DemoSession).where(
                DemoSession.organization_id == organization_id,
                DemoSession.status.in_({DemoSessionStatus.READY, DemoSessionStatus.RUNNING}),
            )
        )
        if active is not None:
            raise ApiError(
                status_code=status.HTTP_409_CONFLICT,
                code="DEMO_SESSION_ACTIVE",
                message="Reset or complete the active demo session first.",
            )
        item = DemoSession(
            organization_id=organization_id,
            pilot_id=workspace.id,
            site_id=workspace.site_id,
            edge_device_id=workspace.edge_device_id,
            camera_id=camera_id,
            approved_asset_id=approved_asset_id,
            status=DemoSessionStatus.RUNNING,
            created_by_user_id=user_id,
            started_at=utc_now(),
        )
        self.session.add(item)
        AuditService.record(
            self.session,
            organization_id=organization_id,
            user_id=user_id,
            actor_type="user",
            action="demo_session_started",
            entity_type="demo_session",
            entity_id=item.id,
            ip_address=ip_address,
            metadata={"approved_asset_id": approved_asset_id, "label": "Demo"},
        )
        self.session.commit()
        return item

    def get_demo_session(
        self, *, organization_id: uuid.UUID, demo_session_id: uuid.UUID | None = None
    ) -> DemoSession:
        query = select(DemoSession).where(DemoSession.organization_id == organization_id)
        if demo_session_id is not None:
            query = query.where(DemoSession.id == demo_session_id)
        else:
            query = query.order_by(DemoSession.created_at.desc())
        item = self.session.scalar(query)
        if item is None:
            self._not_found("DEMO_SESSION_NOT_FOUND", "Demo session was not found.")
        return item

    def get_edge_demo_session(
        self, *, organization_id: uuid.UUID, edge_device_id: uuid.UUID, demo_session_id: uuid.UUID
    ) -> DemoSession:
        item = self.session.scalar(
            select(DemoSession).where(
                DemoSession.id == demo_session_id,
                DemoSession.organization_id == organization_id,
                DemoSession.edge_device_id == edge_device_id,
                DemoSession.status == DemoSessionStatus.RUNNING,
            )
        )
        if item is None:
            self._not_found("DEMO_SESSION_NOT_FOUND", "Demo session was not found.")
        return item

    def complete_demo_session(
        self,
        *,
        organization_id: uuid.UUID,
        user_id: uuid.UUID,
        demo_session_id: uuid.UUID,
        ip_address: str | None,
    ) -> DemoSession:
        item = self.get_demo_session(
            organization_id=organization_id, demo_session_id=demo_session_id
        )
        if item.status == DemoSessionStatus.RUNNING:
            item.status = DemoSessionStatus.COMPLETED
            item.completed_at = utc_now()
            AuditService.record(
                self.session,
                organization_id=organization_id,
                user_id=user_id,
                actor_type="user",
                action="demo_session_completed",
                entity_type="demo_session",
                entity_id=item.id,
                ip_address=ip_address,
            )
            self.session.commit()
        return item

    def reset_demo_session(
        self,
        *,
        organization_id: uuid.UUID,
        user_id: uuid.UUID,
        demo_session_id: uuid.UUID,
        ip_address: str | None,
    ) -> DemoSession:
        item = self.get_demo_session(
            organization_id=organization_id, demo_session_id=demo_session_id
        )
        item.status = DemoSessionStatus.RESET
        item.reset_at = utc_now()
        events = list(
            self.session.scalars(
                select(Event).where(
                    Event.organization_id == organization_id,
                    Event.demo_session_id == item.id,
                    Event.data_origin == EventDataOrigin.DEMO,
                )
            )
        )
        for event in events:
            event.status = EventStatus.ARCHIVED
            event.archived_at = item.reset_at
        AuditService.record(
            self.session,
            organization_id=organization_id,
            user_id=user_id,
            actor_type="user",
            action="demo_session_reset",
            entity_type="demo_session",
            entity_id=item.id,
            ip_address=ip_address,
            metadata={"archived_demo_event_count": len(events), "live_events_changed": 0},
        )
        self.session.commit()
        return item

    def workspace_response(self, item: PilotWorkspace) -> PilotWorkspaceResponse:
        return PilotWorkspaceResponse(
            id=item.id,
            organization_id=item.organization_id,
            name=item.name,
            status=cast("object", item.status.value),
            conversion_state=cast("object", item.conversion_state.value),
            site_id=item.site_id,
            site_name=item.site.name,
            edge_device_id=item.edge_device_id,
            edge_device_name=item.edge_device.name,
            camera_ids=[link.camera_id for link in item.camera_links],
            cameras=[
                PilotCameraSummary(
                    id=link.camera.id,
                    name=link.camera.name,
                    status=link.camera.status.value,
                    enabled=link.camera.enabled,
                )
                for link in item.camera_links
            ],
            responsible_operator_ids=[link.user_id for link in item.operator_links],
            responsible_operators=[
                PilotOperatorSummary(
                    id=link.user.id,
                    display_name=f"{link.user.first_name} {link.user.last_name}",
                    role=link.user.role.value,
                    status=link.user.status.value,
                )
                for link in item.operator_links
            ],
            enabled_detection_packs=item.enabled_detection_packs,
            retention_policy=PilotRetentionPolicy.model_validate(item.retention_policy),
            notification_policy=PilotNotificationPolicy.model_validate(item.notification_policy),
            hardware_profile=PilotHardwareProfile.model_validate(item.hardware_profile),
            known_limitations=item.known_limitations,
            start_date=item.start_date,
            end_date=item.end_date,
            created_at=item.created_at,
            updated_at=item.updated_at,
        )

    @staticmethod
    def missed_feedback_response(item: PilotMissedEventFeedback) -> MissedEventFeedbackResponse:
        return MissedEventFeedbackResponse(
            id=item.id,
            camera_id=item.camera_id,
            detection_pack=item.detection_pack,
            occurred_at=item.occurred_at,
            created_at=item.created_at,
        )

    @staticmethod
    def demo_response(item: DemoSession) -> DemoSessionResponse:
        return DemoSessionResponse(
            id=item.id,
            organization_id=item.organization_id,
            pilot_id=item.pilot_id,
            camera_id=item.camera_id,
            approved_asset_id=item.approved_asset_id,
            status=cast("object", item.status.value),
            started_at=item.started_at,
            completed_at=item.completed_at,
            reset_at=item.reset_at,
            created_at=item.created_at,
            updated_at=item.updated_at,
        )

    @staticmethod
    def _step(key: str, label: str, complete: bool, source: str, guidance: str) -> OnboardingStep:
        return OnboardingStep(
            key=cast("object", key),
            label=label,
            complete=complete,
            source=cast("object", source),
            guidance=guidance,
        )

    def _site(self, organization_id: uuid.UUID, site_id: uuid.UUID) -> Site:
        item = self.session.scalar(
            select(Site).where(Site.id == site_id, Site.organization_id == organization_id)
        )
        if item is None:
            self._not_found("SITE_NOT_FOUND", "Site was not found.")
        return item

    def _edge(self, organization_id: uuid.UUID, edge_device_id: uuid.UUID) -> EdgeDevice:
        item = self.session.scalar(
            select(EdgeDevice).where(
                EdgeDevice.id == edge_device_id,
                EdgeDevice.organization_id == organization_id,
                EdgeDevice.deleted_at.is_(None),
                EdgeDevice.revoked_at.is_(None),
                EdgeDevice.pairing_status == PairingStatus.PAIRED,
            )
        )
        if item is None:
            self._not_found("EDGE_DEVICE_NOT_FOUND", "Edge device was not found.")
        return item

    def _cameras(
        self,
        *,
        organization_id: uuid.UUID,
        site_id: uuid.UUID,
        edge_device_id: uuid.UUID,
        camera_ids: list[uuid.UUID],
    ) -> list[Camera]:
        items = list(
            self.session.scalars(
                select(Camera).where(
                    Camera.organization_id == organization_id,
                    Camera.id.in_(camera_ids),
                    Camera.site_id == site_id,
                    Camera.edge_device_id == edge_device_id,
                    Camera.deleted_at.is_(None),
                    Camera.enabled.is_(True),
                )
            )
        )
        if len(items) != len(camera_ids):
            self._not_found("CAMERA_NOT_FOUND", "One or more pilot cameras were not found.")
        return items

    def _operators(self, organization_id: uuid.UUID, user_ids: list[uuid.UUID]) -> list[User]:
        items = list(
            self.session.scalars(
                select(User).where(
                    User.organization_id == organization_id,
                    User.id.in_(user_ids),
                    User.status == UserStatus.ACTIVE,
                    User.deleted_at.is_(None),
                )
            )
        )
        if len(items) != len(user_ids):
            self._not_found("PILOT_OPERATOR_NOT_FOUND", "One or more operators were not found.")
        return items

    @staticmethod
    def _not_found(code: str, message: str) -> NoReturn:
        raise ApiError(status_code=status.HTTP_404_NOT_FOUND, code=code, message=message)
