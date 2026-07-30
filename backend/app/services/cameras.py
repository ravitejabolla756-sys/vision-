from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import cast

from fastapi import status
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.api.errors import ApiError
from app.api.pagination import CursorPayload, encode_cursor
from app.api.schemas.camera import (
    CameraCountingConfigRequest,
    CameraCountingConfigResponse,
    CameraCreateRequest,
    CameraHealthReportResponse,
    CameraHealthStatus,
    CameraResponse,
    CameraUpdateRequest,
    CountingLine,
    EdgeCameraHealthBatchRequest,
    EdgeCameraHealthBatchResponse,
    EdgeCameraHealthResult,
    EdgeConfigCamera,
    EdgeConfigCameraZone,
    EdgeConfigResponse,
    EdgeRecordingSettings,
    ObjectCountingSettings,
    ZoneCreateRequest,
    ZoneKind,
    ZoneResponse,
    ZoneUpdateRequest,
)
from app.core.config import Settings
from app.db.enums import CameraStatus, PairingStatus, ZoneType
from app.db.models import (
    Camera,
    CameraHealthReport,
    EdgeDevice,
    RecordingPolicy,
    Site,
    Zone,
)
from app.services.audit import AuditService
from app.services.model_registry import ModelRegistryService


def utc_now() -> datetime:
    return datetime.now(UTC)


@dataclass(slots=True)
class Page[T]:
    items: list[T]
    next_cursor: str | None
    has_more: bool


class CameraService:
    def __init__(self, *, session: Session, settings: Settings) -> None:
        self.session = session
        self.settings = settings

    def create_camera(
        self,
        *,
        organization_id: uuid.UUID,
        actor_user_id: uuid.UUID,
        payload: CameraCreateRequest,
        ip_address: str | None,
    ) -> Camera:
        edge_device = self._get_assignable_edge_device(
            organization_id=organization_id,
            edge_device_id=payload.edge_device_id,
        )
        site = self._get_site(organization_id=organization_id, site_id=payload.site_id)
        camera = Camera(
            organization_id=organization_id,
            edge_device_id=edge_device.id,
            site_id=site.id if site else None,
            created_by_user_id=actor_user_id,
            name=payload.name,
            location=payload.location_name,
            location_name=payload.location_name,
            manufacturer=payload.manufacturer,
            model=payload.model,
            serial_fingerprint=payload.serial_fingerprint,
            enabled=payload.enabled,
            status=CameraStatus.PENDING if payload.enabled else CameraStatus.DISABLED,
        )
        self.session.add(camera)
        self._bump_config_revision(edge_device)
        AuditService.record(
            self.session,
            organization_id=organization_id,
            user_id=actor_user_id,
            actor_type="user",
            action="camera_created",
            entity_type="camera",
            entity_id=camera.id,
            ip_address=ip_address,
            metadata={"edge_device_id": str(edge_device.id)},
        )
        self._commit_unique("CAMERA_NAME_CONFLICT", "Camera name is already used.")
        return camera

    def list_cameras(
        self,
        *,
        organization_id: uuid.UUID,
        limit: int,
        cursor: CursorPayload | None,
        search: str | None,
        edge_device_id: uuid.UUID | None,
        health_status: CameraStatus | None,
        enabled: bool | None,
    ) -> Page[Camera]:
        query = select(Camera).where(
            Camera.organization_id == organization_id,
            Camera.deleted_at.is_(None),
        )
        if search:
            pattern = f"%{search.lower()}%"
            query = query.where(
                or_(
                    func.lower(Camera.name).like(pattern),
                    func.lower(Camera.location_name).like(pattern),
                    func.lower(Camera.location).like(pattern),
                )
            )
        if edge_device_id is not None:
            query = query.where(Camera.edge_device_id == edge_device_id)
        if enabled is not None:
            query = query.where(Camera.enabled == enabled)

        rows = list(
            self.session.scalars(
                query.order_by(Camera.created_at.desc(), Camera.id.desc()).limit(limit + 1)
            )
        )
        if cursor is not None:
            rows = [
                camera
                for camera in rows
                if camera.created_at < cursor.created_at
                or (camera.created_at == cursor.created_at and camera.id < cursor.id)
            ]
        if health_status is not None:
            rows = [
                camera
                for camera in rows
                if self.effective_camera_status(camera) == health_status.value
            ]
        return self._page(rows, limit)

    def get_camera(self, *, organization_id: uuid.UUID, camera_id: uuid.UUID) -> Camera:
        camera = self.session.scalar(
            select(Camera).where(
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
        return camera

    def update_camera(
        self,
        *,
        organization_id: uuid.UUID,
        actor_user_id: uuid.UUID,
        camera_id: uuid.UUID,
        payload: CameraUpdateRequest,
        ip_address: str | None,
    ) -> Camera:
        camera = self.get_camera(organization_id=organization_id, camera_id=camera_id)
        old_edge_device_id = camera.edge_device_id
        changed_fields: list[str] = []
        if "site_id" in payload.model_fields_set:
            site = self._get_site(organization_id=organization_id, site_id=payload.site_id)
            camera.site_id = site.id if site else None
            changed_fields.append("site_id")
        if payload.edge_device_id is not None and payload.edge_device_id != camera.edge_device_id:
            edge_device = self._get_assignable_edge_device(
                organization_id=organization_id,
                edge_device_id=payload.edge_device_id,
            )
            camera.edge_device_id = edge_device.id
            self._bump_config_revision(edge_device)
            changed_fields.append("edge_device_id")
        for field_name in (
            "name",
            "location_name",
            "manufacturer",
            "model",
            "serial_fingerprint",
            "enabled",
        ):
            value = getattr(payload, field_name)
            if value is not None:
                setattr(camera, field_name, value)
                changed_fields.append(field_name)
                if field_name == "location_name":
                    camera.location = value
        if payload.enabled is False:
            camera.status = CameraStatus.DISABLED
        elif payload.enabled is True and camera.status == CameraStatus.DISABLED:
            camera.status = CameraStatus.PENDING
        self._bump_config_revision_for_camera(camera)
        AuditService.record(
            self.session,
            organization_id=organization_id,
            user_id=actor_user_id,
            actor_type="user",
            action="camera_updated",
            entity_type="camera",
            entity_id=camera.id,
            ip_address=ip_address,
            metadata={"fields": sorted(set(changed_fields))},
        )
        if old_edge_device_id != camera.edge_device_id:
            old_device = self.session.get(EdgeDevice, old_edge_device_id)
            if old_device is not None:
                self._bump_config_revision(old_device)
            AuditService.record(
                self.session,
                organization_id=organization_id,
                user_id=actor_user_id,
                actor_type="user",
                action="camera_assigned",
                entity_type="camera",
                entity_id=camera.id,
                ip_address=ip_address,
                metadata={"edge_device_id": str(camera.edge_device_id)},
            )
        self._commit_unique("CAMERA_NAME_CONFLICT", "Camera name is already used.")
        return camera

    def deactivate_camera(
        self,
        *,
        organization_id: uuid.UUID,
        actor_user_id: uuid.UUID,
        camera_id: uuid.UUID,
        ip_address: str | None,
    ) -> Camera:
        camera = self.get_camera(organization_id=organization_id, camera_id=camera_id)
        if camera.deactivated_at is None:
            camera.deactivated_at = utc_now()
            camera.enabled = False
            camera.status = CameraStatus.DISABLED
            self._bump_config_revision_for_camera(camera)
            AuditService.record(
                self.session,
                organization_id=organization_id,
                user_id=actor_user_id,
                actor_type="user",
                action="camera_deactivated",
                entity_type="camera",
                entity_id=camera.id,
                ip_address=ip_address,
            )
            self.session.commit()
        return camera

    def reactivate_camera(
        self,
        *,
        organization_id: uuid.UUID,
        actor_user_id: uuid.UUID,
        camera_id: uuid.UUID,
        ip_address: str | None,
    ) -> Camera:
        camera = self.get_camera(organization_id=organization_id, camera_id=camera_id)
        if camera.deactivated_at is not None or not camera.enabled:
            camera.deactivated_at = None
            camera.enabled = True
            camera.status = CameraStatus.PENDING
            self._bump_config_revision_for_camera(camera)
            AuditService.record(
                self.session,
                organization_id=organization_id,
                user_id=actor_user_id,
                actor_type="user",
                action="camera_reactivated",
                entity_type="camera",
                entity_id=camera.id,
                ip_address=ip_address,
            )
            self.session.commit()
        return camera

    def create_zone(
        self,
        *,
        organization_id: uuid.UUID,
        actor_user_id: uuid.UUID,
        camera_id: uuid.UUID,
        payload: ZoneCreateRequest,
        ip_address: str | None,
    ) -> Zone:
        camera = self.get_camera(organization_id=organization_id, camera_id=camera_id)
        zone = Zone(
            organization_id=organization_id,
            camera_id=camera.id,
            name=payload.name,
            zone_type=ZoneType(payload.zone_type),
            normalized_polygon=[point.model_dump() for point in payload.normalized_polygon],
            intrusion_enabled=payload.zone_type == "restricted",
            crowd_enabled=payload.zone_type == "crowd",
            crowd_threshold=payload.crowd_threshold,
            schedule_config=payload.schedule_config,
            deleted_at=None if payload.enabled else utc_now(),
        )
        self.session.add(zone)
        self._bump_config_revision_for_camera(camera)
        AuditService.record(
            self.session,
            organization_id=organization_id,
            user_id=actor_user_id,
            actor_type="user",
            action="zone_created",
            entity_type="zone",
            entity_id=zone.id,
            ip_address=ip_address,
            metadata={"camera_id": str(camera.id), "zone_type": payload.zone_type},
        )
        self._commit_unique("ZONE_NAME_CONFLICT", "Zone name is already used for this camera.")
        return zone

    def list_zones(self, *, organization_id: uuid.UUID, camera_id: uuid.UUID) -> list[Zone]:
        self.get_camera(organization_id=organization_id, camera_id=camera_id)
        return list(
            self.session.scalars(
                select(Zone)
                .where(
                    Zone.organization_id == organization_id,
                    Zone.camera_id == camera_id,
                    Zone.deleted_at.is_(None),
                )
                .order_by(Zone.created_at.asc(), Zone.id.asc())
            )
        )

    def get_zone(
        self,
        *,
        organization_id: uuid.UUID,
        camera_id: uuid.UUID,
        zone_id: uuid.UUID,
    ) -> Zone:
        zone = self.session.scalar(
            select(Zone).where(
                Zone.id == zone_id,
                Zone.camera_id == camera_id,
                Zone.organization_id == organization_id,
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

    def update_zone(
        self,
        *,
        organization_id: uuid.UUID,
        actor_user_id: uuid.UUID,
        camera_id: uuid.UUID,
        zone_id: uuid.UUID,
        payload: ZoneUpdateRequest,
        ip_address: str | None,
    ) -> Zone:
        zone = self.get_zone(
            organization_id=organization_id,
            camera_id=camera_id,
            zone_id=zone_id,
        )
        changed_fields: list[str] = []
        if payload.name is not None:
            zone.name = payload.name
            changed_fields.append("name")
        if payload.zone_type is not None:
            zone.zone_type = ZoneType(payload.zone_type)
            changed_fields.append("zone_type")
        if payload.normalized_polygon is not None:
            zone.normalized_polygon = [point.model_dump() for point in payload.normalized_polygon]
            changed_fields.append("normalized_polygon")
        if payload.crowd_threshold is not None:
            zone.crowd_threshold = payload.crowd_threshold
            changed_fields.append("crowd_threshold")
        if payload.schedule_config is not None:
            zone.schedule_config = payload.schedule_config
            changed_fields.append("schedule_config")
        if payload.enabled is False:
            zone.deleted_at = utc_now()
            changed_fields.append("enabled")
        self._bump_config_revision_for_camera(zone.camera)
        AuditService.record(
            self.session,
            organization_id=organization_id,
            user_id=actor_user_id,
            actor_type="user",
            action="zone_updated",
            entity_type="zone",
            entity_id=zone.id,
            ip_address=ip_address,
            metadata={"fields": sorted(set(changed_fields))},
        )
        self._commit_unique("ZONE_NAME_CONFLICT", "Zone name is already used for this camera.")
        return zone

    def remove_zone(
        self,
        *,
        organization_id: uuid.UUID,
        actor_user_id: uuid.UUID,
        camera_id: uuid.UUID,
        zone_id: uuid.UUID,
        ip_address: str | None,
    ) -> Zone:
        zone = self.get_zone(
            organization_id=organization_id,
            camera_id=camera_id,
            zone_id=zone_id,
        )
        zone.deleted_at = utc_now()
        self._bump_config_revision_for_camera(zone.camera)
        AuditService.record(
            self.session,
            organization_id=organization_id,
            user_id=actor_user_id,
            actor_type="user",
            action="zone_removed",
            entity_type="zone",
            entity_id=zone.id,
            ip_address=ip_address,
            metadata={"camera_id": str(camera_id)},
        )
        self.session.commit()
        return zone

    def counting_config(
        self, *, organization_id: uuid.UUID, camera_id: uuid.UUID
    ) -> CameraCountingConfigResponse:
        camera = self.get_camera(organization_id=organization_id, camera_id=camera_id)
        return self._counting_config_response(camera)

    def update_counting_config(
        self,
        *,
        organization_id: uuid.UUID,
        actor_user_id: uuid.UUID,
        camera_id: uuid.UUID,
        payload: CameraCountingConfigRequest,
        ip_address: str | None,
    ) -> CameraCountingConfigResponse:
        camera = self.get_camera(organization_id=organization_id, camera_id=camera_id)
        people = [line.model_dump(mode="json") for line in payload.lines if line.target == "people"]
        vehicles = [
            line.model_dump(mode="json") for line in payload.lines if line.target == "vehicles"
        ]
        people_config = dict(camera.people_intelligence_config or {})
        vehicle_config = dict(camera.vehicle_intelligence_config or {})
        people_config["lines"] = people
        vehicle_config["lines"] = vehicles
        camera.people_intelligence_config = people_config
        camera.vehicle_intelligence_config = vehicle_config
        settings = (
            ObjectCountingSettings.model_validate(camera.object_counting_config or {})
            if payload.settings is None
            else payload.settings
        )
        if payload.settings is not None:
            camera.object_counting_config = payload.settings.model_dump(mode="json")
        self._bump_config_revision_for_camera(camera)
        AuditService.record(
            self.session,
            organization_id=organization_id,
            user_id=actor_user_id,
            actor_type="user",
            action="camera_counting_config_updated",
            entity_type="camera",
            entity_id=camera.id,
            ip_address=ip_address,
            metadata={
                "people_lines": len(people),
                "vehicle_lines": len(vehicles),
                "counting_enabled": settings.counting_enabled,
                "counting_mode_count": len(settings.counting_modes),
                "count_class_count": len(settings.count_classes),
            },
        )
        self.session.commit()
        return self._counting_config_response(camera)

    @staticmethod
    def _counting_config_response(camera: Camera) -> CameraCountingConfigResponse:
        lines: list[CountingLine] = []
        for config in (camera.people_intelligence_config, camera.vehicle_intelligence_config):
            if config is None:
                continue
            raw_lines = config.get("lines", [])
            if isinstance(raw_lines, list):
                lines.extend(CountingLine.model_validate(item) for item in raw_lines)
        settings = ObjectCountingSettings.model_validate(camera.object_counting_config or {})
        return CameraCountingConfigResponse(
            camera_id=camera.id,
            lines=lines,
            settings=settings,
        )

    @staticmethod
    def _edge_intelligence_config(config: dict[str, object] | None) -> dict[str, object] | None:
        if config is None:
            return None
        raw_lines = config.get("lines", [])
        if not isinstance(raw_lines, list):
            return None
        result = {key: value for key, value in config.items() if key != "lines"}
        edge_lines: list[dict[str, object]] = []
        for raw in raw_lines:
            line = CountingLine.model_validate(raw)
            dx = line.end.x - line.start.x
            dy = line.end.y - line.start.y
            length = (dx * dx + dy * dy) ** 0.5
            sign = -1.0 if line.reverse_direction else 1.0
            edge_lines.append(
                {
                    "id": line.id,
                    "direction": line.direction,
                    "start": line.start.model_dump(),
                    "end": line.end.model_dump(),
                    "direction_vector": {
                        "x": sign * (-dy / length),
                        "y": sign * (dx / length),
                    },
                }
            )
        result["lines"] = edge_lines
        return result

    def health_history(
        self, *, organization_id: uuid.UUID, camera_id: uuid.UUID
    ) -> tuple[Camera, list[CameraHealthReport]]:
        camera = self.get_camera(organization_id=organization_id, camera_id=camera_id)
        reports = list(
            self.session.scalars(
                select(CameraHealthReport)
                .where(
                    CameraHealthReport.organization_id == organization_id,
                    CameraHealthReport.camera_id == camera_id,
                )
                .order_by(CameraHealthReport.received_at.desc())
                .limit(self.settings.camera_health_history_limit)
            )
        )
        return camera, reports

    def edge_config(
        self,
        *,
        device: EdgeDevice,
        since_version: int | None,
    ) -> EdgeConfigResponse:
        current_revision = device.config_revision
        unchanged = since_version is not None and since_version >= current_revision
        cameras: list[EdgeConfigCamera] = []
        if not unchanged:
            rows = list(
                self.session.scalars(
                    select(Camera)
                    .options(selectinload(Camera.zones))
                    .where(
                        Camera.organization_id == device.organization_id,
                        Camera.edge_device_id == device.id,
                        Camera.enabled.is_(True),
                        Camera.deactivated_at.is_(None),
                        Camera.deleted_at.is_(None),
                    )
                    .order_by(Camera.created_at.asc(), Camera.id.asc())
                )
            )
            cameras = [self.edge_config_camera_response(camera) for camera in rows]
        return EdgeConfigResponse(
            config_revision=current_revision,
            organization_id=device.organization_id,
            edge_device_id=device.id,
            unchanged=unchanged,
            edge_device={"id": str(device.id), "display_name": device.name},
            heartbeat_interval_seconds=self.settings.edge_heartbeat_interval_seconds,
            camera_health_expected_interval_seconds=(
                self.settings.camera_health_expected_interval_seconds
            ),
            server_time=utc_now(),
            cameras=cameras,
        )

    def record_edge_health(
        self,
        *,
        device: EdgeDevice,
        payload: EdgeCameraHealthBatchRequest,
    ) -> EdgeCameraHealthBatchResponse:
        if len(payload.reports) > self.settings.camera_health_max_batch_size:
            raise ApiError(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                code="HEALTH_BATCH_TOO_LARGE",
                message="The camera health batch is too large.",
            )
        results: list[EdgeCameraHealthResult] = []
        accepted = 0
        received_at = utc_now()
        for item in payload.reports:
            existing = self.session.get(CameraHealthReport, item.report_id)
            if existing is not None:
                results.append(
                    EdgeCameraHealthResult(
                        report_id=item.report_id,
                        camera_id=item.camera_id,
                        accepted=True,
                        status="duplicate",
                    )
                )
                accepted += 1
                continue
            camera = self.session.scalar(
                select(Camera).where(
                    Camera.id == item.camera_id,
                    Camera.organization_id == device.organization_id,
                    Camera.deleted_at.is_(None),
                )
            )
            if camera is None or camera.edge_device_id != device.id or not camera.enabled:
                results.append(
                    EdgeCameraHealthResult(
                        report_id=item.report_id,
                        camera_id=item.camera_id,
                        accepted=False,
                        status="rejected",
                        code="CAMERA_NOT_ASSIGNED",
                    )
                )
                continue
            safe_summary = sanitize_error_summary(item.error_summary)
            report = CameraHealthReport(
                id=item.report_id,
                organization_id=device.organization_id,
                camera_id=camera.id,
                edge_device_id=device.id,
                status=CameraStatus(item.status),
                received_at=received_at,
                edge_observed_at=item.edge_observed_at,
                observed_fps=item.observed_fps,
                latency_ms=item.latency_ms,
                packet_loss_percent=item.packet_loss_percent,
                error_code=sanitize_error_code(item.error_code),
                error_summary=safe_summary,
                safe_metadata=sanitize_metadata(item.safe_metadata),
            )
            self.session.add(report)
            camera.status = report.status
            camera.last_heartbeat_at = received_at
            camera.last_health_report_at = received_at
            camera.latest_observed_fps = report.observed_fps
            camera.latest_latency_ms = report.latency_ms
            camera.latest_packet_loss_percent = report.packet_loss_percent
            camera.last_error_code = report.error_code
            camera.last_error_summary = report.error_summary
            results.append(
                EdgeCameraHealthResult(
                    report_id=item.report_id,
                    camera_id=item.camera_id,
                    accepted=True,
                    status="accepted",
                )
            )
            accepted += 1
        self.session.commit()
        return EdgeCameraHealthBatchResponse(
            accepted_count=accepted,
            rejected_count=len(results) - accepted,
            results=results,
        )

    def effective_camera_status(self, camera: Camera) -> str:
        if not camera.enabled or camera.deactivated_at is not None:
            return CameraStatus.DISABLED.value
        if camera.last_health_report_at is None:
            return camera.status.value
        received_at = camera.last_health_report_at
        if received_at.tzinfo is None:
            received_at = received_at.replace(tzinfo=UTC)
        if (
            utc_now() - received_at
        ).total_seconds() > self.settings.camera_offline_threshold_seconds:
            return CameraStatus.OFFLINE.value
        return camera.status.value

    def camera_response(self, camera: Camera) -> CameraResponse:
        return CameraResponse(
            id=camera.id,
            organization_id=camera.organization_id,
            edge_device_id=camera.edge_device_id,
            site_id=camera.site_id,
            name=camera.name,
            location_name=camera.location_name or camera.location,
            manufacturer=camera.manufacturer,
            model=camera.model,
            serial_fingerprint=camera.serial_fingerprint,
            enabled=camera.enabled,
            status=cast("CameraHealthStatus", self.effective_camera_status(camera)),
            last_health_report_at=camera.last_health_report_at,
            last_error_code=camera.last_error_code,
            last_error_summary=camera.last_error_summary,
            latest_observed_fps=camera.latest_observed_fps,
            latest_latency_ms=camera.latest_latency_ms,
            latest_packet_loss_percent=camera.latest_packet_loss_percent,
            created_at=camera.created_at,
            updated_at=camera.updated_at,
            deactivated_at=camera.deactivated_at,
        )

    @staticmethod
    def zone_response(zone: Zone) -> ZoneResponse:
        return ZoneResponse(
            id=zone.id,
            camera_id=zone.camera_id,
            name=zone.name,
            zone_type=zone.zone_type.value,
            normalized_polygon=zone.normalized_polygon,
            enabled=zone.deleted_at is None,
            crowd_threshold=zone.crowd_threshold,
            schedule_config=zone.schedule_config,
            created_at=zone.created_at,
            updated_at=zone.updated_at,
            deactivated_at=zone.deleted_at,
        )

    @staticmethod
    def health_report_response(report: CameraHealthReport) -> CameraHealthReportResponse:
        return CameraHealthReportResponse(
            id=report.id,
            camera_id=report.camera_id,
            edge_device_id=report.edge_device_id,
            status=report.status.value,
            received_at=report.received_at,
            edge_observed_at=report.edge_observed_at,
            observed_fps=report.observed_fps,
            latency_ms=report.latency_ms,
            packet_loss_percent=report.packet_loss_percent,
            error_code=report.error_code,
            error_summary=report.error_summary,
            safe_metadata=report.safe_metadata,
        )

    def edge_config_camera_response(self, camera: Camera) -> EdgeConfigCamera:
        zones = [
            EdgeConfigCameraZone(
                id=zone.id,
                name=zone.name,
                zone_type=cast("ZoneKind", zone.zone_type.value),
                normalized_polygon=zone.normalized_polygon,
                crowd_threshold=zone.crowd_threshold,
                schedule_config=zone.schedule_config,
            )
            for zone in camera.zones
            if zone.deleted_at is None
        ]
        registry = ModelRegistryService(session=self.session)
        assignments = registry.effective_assignments(camera)
        policy = self._effective_recording_policy(camera)
        return EdgeConfigCamera(
            id=camera.id,
            site_id=camera.site_id,
            name=camera.name,
            location_name=camera.location_name or camera.location,
            manufacturer=camera.manufacturer,
            model=camera.model,
            serial_fingerprint=camera.serial_fingerprint,
            people_intelligence=self._edge_intelligence_config(camera.people_intelligence_config),
            vehicle_intelligence=self._edge_intelligence_config(camera.vehicle_intelligence_config),
            object_counting=(
                None
                if camera.object_counting_config is None
                else ObjectCountingSettings.model_validate(camera.object_counting_config)
            ),
            recording=(
                None
                if policy is None
                else EdgeRecordingSettings(
                    enabled=policy.enabled,
                    segment_duration_seconds=policy.segment_duration_seconds,
                    retention_days=policy.retention_days,
                    record_audio=policy.record_audio,
                )
            ),
            status=cast("CameraHealthStatus", self.effective_camera_status(camera)),
            zones=zones,
            model_assignments=[registry.edge_assignment_response(item) for item in assignments],
        )

    def _effective_recording_policy(self, camera: Camera) -> RecordingPolicy | None:
        policies = list(
            self.session.scalars(
                select(RecordingPolicy)
                .where(
                    RecordingPolicy.organization_id == camera.organization_id,
                    RecordingPolicy.enabled.is_(True),
                    or_(
                        RecordingPolicy.camera_id == camera.id,
                        RecordingPolicy.site_id == camera.site_id,
                        (RecordingPolicy.camera_id.is_(None) & RecordingPolicy.site_id.is_(None)),
                    ),
                )
                .order_by(RecordingPolicy.updated_at.desc(), RecordingPolicy.id.asc())
            )
        )
        for policy in policies:
            if policy.camera_id == camera.id:
                return policy
        for policy in policies:
            if camera.site_id is not None and policy.site_id == camera.site_id:
                return policy
        return next(
            (policy for policy in policies if policy.camera_id is None and policy.site_id is None),
            None,
        )

    def _get_site(self, *, organization_id: uuid.UUID, site_id: uuid.UUID | None) -> Site | None:
        if site_id is None:
            return None
        site = self.session.scalar(
            select(Site).where(Site.id == site_id, Site.organization_id == organization_id)
        )
        if site is None:
            raise ApiError(
                status_code=status.HTTP_404_NOT_FOUND,
                code="SITE_NOT_FOUND",
                message="Site was not found.",
            )
        return site

    def _get_assignable_edge_device(
        self,
        *,
        organization_id: uuid.UUID,
        edge_device_id: uuid.UUID,
    ) -> EdgeDevice:
        edge_device = self.session.scalar(
            select(EdgeDevice).where(
                EdgeDevice.id == edge_device_id,
                EdgeDevice.organization_id == organization_id,
                EdgeDevice.deleted_at.is_(None),
                EdgeDevice.revoked_at.is_(None),
                EdgeDevice.pairing_status == PairingStatus.PAIRED,
            )
        )
        if edge_device is None:
            raise ApiError(
                status_code=status.HTTP_404_NOT_FOUND,
                code="EDGE_DEVICE_NOT_FOUND",
                message="Edge device was not found.",
            )
        return edge_device

    @staticmethod
    def _bump_config_revision(edge_device: EdgeDevice) -> None:
        edge_device.config_revision += 1

    def _bump_config_revision_for_camera(self, camera: Camera) -> None:
        edge_device = self.session.get(EdgeDevice, camera.edge_device_id)
        if edge_device is not None:
            self._bump_config_revision(edge_device)

    def _commit_unique(self, code: str, message: str) -> None:
        try:
            self.session.commit()
        except IntegrityError as exc:
            self.session.rollback()
            raise ApiError(
                status_code=status.HTTP_409_CONFLICT, code=code, message=message
            ) from exc

    @staticmethod
    def _page[T](rows: list[T], limit: int) -> Page[T]:
        has_more = len(rows) > limit
        items = rows[:limit]
        next_cursor = None
        if has_more and items:
            last = items[-1]
            next_cursor = encode_cursor(created_at=last.created_at, item_id=last.id)  # type: ignore[attr-defined]
        return Page(items=items, next_cursor=next_cursor, has_more=has_more)


def sanitize_error_code(value: str | None) -> str | None:
    if value is None:
        return None
    safe = "".join(character for character in value if character.isalnum() or character in "_-.")
    return safe[:100] or None


def sanitize_error_summary(value: str | None) -> str | None:
    if value is None:
        return None
    lowered = value.lower()
    forbidden_fragments = ("rtsp://", "password", "authorization", "bearer ", "token", "secret")
    if any(fragment in lowered for fragment in forbidden_fragments):
        return "Redacted camera health error."
    return " ".join(value.split())[:255] or None


def sanitize_metadata(value: dict[str, object] | None) -> dict[str, object] | None:
    if value is None:
        return None
    safe = _sanitize_metadata_mapping(value, depth=0)
    return safe or None


def _sanitize_metadata_mapping(value: dict[str, object], *, depth: int) -> dict[str, object]:
    unsafe_keys = {"url", "rtsp_url", "username", "password", "authorization", "token", "secret"}
    safe: dict[str, object] = {}
    if depth > 2:
        return safe
    for key, item in value.items():
        if key.lower() in unsafe_keys:
            continue
        if isinstance(item, str):
            safe[key] = sanitize_error_summary(item)
        elif isinstance(item, int | float | bool) or item is None:
            safe[key] = item
        elif isinstance(item, dict):
            nested = {
                str(nested_key): nested_value
                for nested_key, nested_value in item.items()
                if isinstance(nested_key, str)
            }
            sanitized = _sanitize_metadata_mapping(nested, depth=depth + 1)
            if sanitized:
                safe[key] = sanitized
    return safe
