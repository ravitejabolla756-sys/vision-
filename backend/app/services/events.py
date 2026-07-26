from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import cast

from fastapi import status
from sqlalchemy import Select, and_, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.api.errors import ApiError
from app.api.pagination import CursorPayload, encode_cursor
from app.api.schemas.event import (
    EdgeEventIngestRequest,
    EdgeEventIngestResponse,
    EventActionRequest,
    EventActionResponse,
    EventMediaCompleteRequest,
    EventMediaResponse,
    EventMediaUploadCreateRequest,
    EventMediaUploadCreateResponse,
    EventResponse,
    FalsePositiveRequest,
    LifecycleStatus,
    MediaAccessResponse,
    MediaKind,
    RetentionCleanupResult,
    SupportedEventType,
)
from app.core.config import Settings
from app.db.enums import (
    CameraStatus,
    EventActionType,
    EventDataOrigin,
    EventSeverity,
    EventStatus,
    EventType,
    MediaType,
    MediaUploadStatus,
    NotificationEvaluationStatus,
)
from app.db.models import (
    Camera,
    DemoSession,
    EdgeDevice,
    Event,
    EventAction,
    EventMedia,
    NotificationEvaluation,
    Zone,
)
from app.services.audit import AuditService
from app.services.realtime import (
    RealtimePublisher,
    publish_event_created,
    publish_event_updated,
    publish_media_updated,
)
from app.services.storage import ObjectNotFoundError, ObjectStorage


def utc_now() -> datetime:
    return datetime.now(UTC)


@dataclass(slots=True)
class Page[T]:
    items: list[T]
    next_cursor: str | None
    has_more: bool


class EventService:
    def __init__(
        self,
        *,
        session: Session,
        settings: Settings,
        storage: ObjectStorage,
        realtime_publisher: RealtimePublisher | None = None,
    ) -> None:
        self.session = session
        self.settings = settings
        self.storage = storage
        self.realtime_publisher = realtime_publisher

    def ingest_edge_event(
        self,
        *,
        device: EdgeDevice,
        payload: EdgeEventIngestRequest,
        demo_session: DemoSession | None = None,
    ) -> EdgeEventIngestResponse:
        existing = self._existing_edge_event(device.id, payload.edge_event_id)
        if existing is not None:
            return EdgeEventIngestResponse(
                event=self.event_response(existing),
                ingestion_status="duplicate",
            )
        camera = self._get_assigned_camera(device=device, camera_id=payload.camera_id)
        if demo_session is not None and camera.id != demo_session.camera_id:
            raise ApiError(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                code="DEMO_CAMERA_MISMATCH",
                message="Demo event camera does not match the approved demo session.",
            )
        zone = self._get_zone_for_camera(
            organization_id=device.organization_id,
            camera_id=camera.id,
            zone_id=payload.zone_id,
        )
        now = utc_now()
        data_origin = (
            EventDataOrigin.DEMO
            if demo_session is not None
            else EventDataOrigin.TEST
            if payload.metadata.simulated
            else EventDataOrigin.LIVE
        )
        event = Event(
            organization_id=device.organization_id,
            edge_device_id=device.id,
            camera_id=camera.id,
            zone_id=None if zone is None else zone.id,
            edge_event_id=payload.edge_event_id,
            event_type=EventType(payload.event_type),
            severity=EventSeverity.MEDIUM,
            data_origin=data_origin,
            demo_session_id=None if demo_session is None else demo_session.id,
            confidence=payload.confidence,
            status=EventStatus.NEW,
            occurred_at=payload.occurred_at,
            edge_detected_at=payload.edge_detected_at,
            edge_received_at=payload.edge_detected_at,
            cloud_received_at=now,
            person_count=payload.person_count,
            event_metadata=payload.metadata.model_dump(mode="json"),
        )
        try:
            self.session.add(event)
            self.session.flush()
            if data_origin != EventDataOrigin.DEMO:
                self.session.add(
                    NotificationEvaluation(
                        organization_id=device.organization_id,
                        event_id=event.id,
                        status=NotificationEvaluationStatus.PENDING,
                        next_attempt_at=now,
                    )
                )
            self.session.commit()
        except IntegrityError:
            self.session.rollback()
            duplicate = self._existing_edge_event(device.id, payload.edge_event_id)
            if duplicate is None:
                raise
            return EdgeEventIngestResponse(
                event=self.event_response(duplicate),
                ingestion_status="duplicate",
            )
        publish_event_created(self.realtime_publisher, event)
        return EdgeEventIngestResponse(event=self.event_response(event), ingestion_status="created")

    def list_events(
        self,
        *,
        organization_id: uuid.UUID,
        limit: int,
        cursor: CursorPayload | None,
        event_type: EventType | None,
        lifecycle_status: EventStatus | None,
        camera_id: uuid.UUID | None,
        zone_id: uuid.UUID | None,
        occurred_from: datetime | None,
        occurred_to: datetime | None,
        min_confidence: float | None,
        max_confidence: float | None,
    ) -> Page[Event]:
        query = self._event_query(organization_id)
        query = query.where(Event.data_origin != EventDataOrigin.DEMO)
        if event_type is not None:
            query = query.where(Event.event_type == event_type)
        if lifecycle_status is not None:
            query = query.where(Event.status == lifecycle_status)
        if camera_id is not None:
            query = query.where(Event.camera_id == camera_id)
        if zone_id is not None:
            query = query.where(Event.zone_id == zone_id)
        if occurred_from is not None:
            query = query.where(Event.occurred_at >= occurred_from)
        if occurred_to is not None:
            query = query.where(Event.occurred_at <= occurred_to)
        if min_confidence is not None:
            query = query.where(Event.confidence >= min_confidence)
        if max_confidence is not None:
            query = query.where(Event.confidence <= max_confidence)
        if cursor is not None:
            query = query.where(
                or_(
                    Event.created_at < cursor.created_at,
                    and_(Event.created_at == cursor.created_at, Event.id < cursor.id),
                )
            )
        rows = list(
            self.session.scalars(
                query.order_by(Event.created_at.desc(), Event.id.desc()).limit(limit + 1)
            )
        )
        return self._page(rows, limit)

    def get_event(self, *, organization_id: uuid.UUID, event_id: uuid.UUID) -> Event:
        event = self.session.scalar(
            self._base_event_query().where(
                Event.organization_id == organization_id, Event.id == event_id
            )
        )
        if event is None:
            raise ApiError(
                status_code=status.HTTP_404_NOT_FOUND,
                code="EVENT_NOT_FOUND",
                message="Event was not found.",
            )
        return event

    def acknowledge(
        self,
        *,
        organization_id: uuid.UUID,
        user_id: uuid.UUID,
        event_id: uuid.UUID,
        payload: EventActionRequest,
        ip_address: str | None,
    ) -> Event:
        return self._staff_action(
            organization_id=organization_id,
            user_id=user_id,
            event_id=event_id,
            action=EventActionType.ACKNOWLEDGED,
            target_status=EventStatus.ACKNOWLEDGED,
            payload=payload,
            ip_address=ip_address,
        )

    def resolve(
        self,
        *,
        organization_id: uuid.UUID,
        user_id: uuid.UUID,
        event_id: uuid.UUID,
        payload: EventActionRequest,
        ip_address: str | None,
    ) -> Event:
        return self._staff_action(
            organization_id=organization_id,
            user_id=user_id,
            event_id=event_id,
            action=EventActionType.RESOLVED,
            target_status=EventStatus.RESOLVED,
            payload=payload,
            ip_address=ip_address,
        )

    def mark_false_positive(
        self,
        *,
        organization_id: uuid.UUID,
        user_id: uuid.UUID,
        event_id: uuid.UUID,
        payload: FalsePositiveRequest,
        ip_address: str | None,
    ) -> Event:
        return self._staff_action(
            organization_id=organization_id,
            user_id=user_id,
            event_id=event_id,
            action=EventActionType.MARKED_FALSE_POSITIVE,
            target_status=EventStatus.FALSE_POSITIVE,
            payload=payload,
            ip_address=ip_address,
        )

    def create_media_upload(
        self,
        *,
        device: EdgeDevice,
        event_id: uuid.UUID,
        payload: EventMediaUploadCreateRequest,
    ) -> EventMediaUploadCreateResponse:
        event = self._get_edge_owned_event(device=device, event_id=event_id)
        self._validate_media_upload(payload)
        current_count = len(event.media_items)
        if current_count >= self.settings.event_max_media_items:
            raise ApiError(
                status_code=status.HTTP_409_CONFLICT,
                code="EVENT_MEDIA_LIMIT_REACHED",
                message="The event already has the maximum number of media items.",
            )
        media_id = uuid.uuid4()
        storage_key = self._object_key(
            organization_id=device.organization_id,
            event_id=event.id,
            media_id=media_id,
            content_type=payload.content_type,
        )
        retention_expires_at = self._retention_expires_at(payload.media_type)
        media = EventMedia(
            id=media_id,
            organization_id=device.organization_id,
            event_id=event.id,
            media_type=MediaType(payload.media_type),
            storage_key=storage_key,
            mime_type=payload.content_type,
            content_type=payload.content_type,
            size_bytes=payload.expected_size_bytes,
            expected_size_bytes=payload.expected_size_bytes,
            upload_status=MediaUploadStatus.PENDING,
            retention_expires_at=retention_expires_at,
            expires_at=retention_expires_at,
        )
        self.session.add(media)
        self.session.commit()
        upload_url = self.storage.presigned_put(
            key=media.storage_key,
            content_type=payload.content_type,
            expires_in_seconds=self.settings.media_upload_url_ttl_seconds,
        )
        return EventMediaUploadCreateResponse(
            id=media.id,
            media_type=cast(MediaKind, media.media_type.value),
            content_type=payload.content_type,
            expected_size_bytes=payload.expected_size_bytes,
            upload_url=upload_url,
            upload_expires_at=utc_now()
            + timedelta(seconds=self.settings.media_upload_url_ttl_seconds),
        )

    def complete_media_upload(
        self,
        *,
        device: EdgeDevice,
        event_id: uuid.UUID,
        media_id: uuid.UUID,
        payload: EventMediaCompleteRequest,
    ) -> EventMedia:
        self._get_edge_owned_event(device=device, event_id=event_id)
        media = self._get_media(
            organization_id=device.organization_id,
            event_id=event_id,
            media_id=media_id,
        )
        if media.upload_status == MediaUploadStatus.UPLOADED:
            return media
        try:
            metadata = self.storage.head_object(key=media.storage_key)
        except ObjectNotFoundError as exc:
            media.upload_status = MediaUploadStatus.FAILED
            self.session.commit()
            raise ApiError(
                status_code=status.HTTP_404_NOT_FOUND,
                code="EVENT_MEDIA_OBJECT_NOT_FOUND",
                message="Uploaded media object was not found.",
            ) from exc
        if media.expected_size_bytes is None or metadata.size_bytes != media.expected_size_bytes:
            media.upload_status = MediaUploadStatus.FAILED
            self.session.commit()
            raise ApiError(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                code="EVENT_MEDIA_SIZE_MISMATCH",
                message="Uploaded media size did not match the expected size.",
            )
        if media.content_type is not None and metadata.content_type not in {
            media.content_type,
            "binary/octet-stream",
        }:
            media.upload_status = MediaUploadStatus.FAILED
            self.session.commit()
            raise ApiError(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                code="EVENT_MEDIA_CONTENT_TYPE_MISMATCH",
                message="Uploaded media content type did not match the expected type.",
            )
        media.actual_size_bytes = metadata.size_bytes
        media.checksum = payload.checksum or metadata.checksum
        media.uploaded_at = utc_now()
        media.upload_status = MediaUploadStatus.UPLOADED
        self.session.commit()
        publish_media_updated(
            self.realtime_publisher,
            organization_id=device.organization_id,
            media=media,
        )
        return media

    def media_access(
        self,
        *,
        organization_id: uuid.UUID,
        user_id: uuid.UUID,
        event_id: uuid.UUID,
        media_id: uuid.UUID,
        ip_address: str | None,
    ) -> MediaAccessResponse:
        event = self.get_event(organization_id=organization_id, event_id=event_id)
        media = self._get_media(
            organization_id=organization_id,
            event_id=event.id,
            media_id=media_id,
        )
        if media.upload_status != MediaUploadStatus.UPLOADED:
            raise ApiError(
                status_code=status.HTTP_404_NOT_FOUND,
                code="EVENT_MEDIA_NOT_AVAILABLE",
                message="Event media was not found.",
            )
        expires_at = utc_now() + timedelta(seconds=self.settings.media_download_url_ttl_seconds)
        access_url = self.storage.presigned_get(
            key=media.storage_key,
            expires_in_seconds=self.settings.media_download_url_ttl_seconds,
        )
        AuditService.record(
            self.session,
            organization_id=organization_id,
            user_id=user_id,
            actor_type="user",
            action="event_media_accessed",
            entity_type="event_media",
            entity_id=media.id,
            ip_address=ip_address,
            metadata={"event_id": str(event.id)},
        )
        self.session.commit()
        return MediaAccessResponse(media_id=media.id, access_url=access_url, expires_at=expires_at)

    def cleanup_expired_media(self, *, dry_run: bool) -> RetentionCleanupResult:
        now = utc_now()
        rows = list(
            self.session.scalars(
                select(EventMedia).where(
                    EventMedia.retention_expires_at <= now,
                    EventMedia.upload_status == MediaUploadStatus.UPLOADED,
                )
            )
        )
        deleted = 0
        missing = 0
        if not dry_run:
            for media in rows:
                try:
                    self.storage.delete_object(key=media.storage_key)
                    deleted += 1
                except ObjectNotFoundError:
                    missing += 1
                media.upload_status = MediaUploadStatus.EXPIRED
            self.session.commit()
        return RetentionCleanupResult(
            dry_run=dry_run,
            expired_count=len(rows),
            deleted_count=deleted,
            missing_count=missing,
        )

    def event_response(self, event: Event) -> EventResponse:
        edge_device_id = event.edge_device_id
        if edge_device_id is None:
            raise ApiError(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                code="EVENT_INVALID",
                message="Event is missing Edge device ownership.",
            )
        return EventResponse(
            id=event.id,
            organization_id=event.organization_id,
            edge_device_id=edge_device_id,
            camera_id=event.camera_id,
            zone_id=event.zone_id,
            edge_event_id=event.edge_event_id,
            event_type=cast(SupportedEventType, event.event_type.value),
            confidence=event.confidence,
            data_origin=event.data_origin.value,
            demo_session_id=event.demo_session_id,
            status=cast(LifecycleStatus, event.status.value),
            occurred_at=event.occurred_at,
            edge_detected_at=event.edge_detected_at,
            cloud_received_at=event.cloud_received_at or event.created_at,
            person_count=event.person_count,
            metadata=event.event_metadata or {},
            media=[self.media_response(media) for media in event.media_items],
            actions=[self.action_response(action) for action in event.actions],
            created_at=event.created_at,
            updated_at=event.updated_at,
        )

    @staticmethod
    def media_response(media: EventMedia) -> EventMediaResponse:
        if media.retention_expires_at is None or media.expected_size_bytes is None:
            raise ApiError(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                code="EVENT_MEDIA_INVALID",
                message="Event media is invalid.",
            )
        return EventMediaResponse(
            id=media.id,
            event_id=media.event_id,
            media_type=cast(MediaKind, media.media_type.value),
            content_type=media.content_type or media.mime_type,
            expected_size_bytes=media.expected_size_bytes,
            actual_size_bytes=media.actual_size_bytes,
            checksum=media.checksum,
            upload_status=media.upload_status.value,
            uploaded_at=media.uploaded_at,
            retention_expires_at=media.retention_expires_at,
            created_at=media.created_at,
        )

    @staticmethod
    def action_response(action: EventAction) -> EventActionResponse:
        return EventActionResponse(
            id=action.id,
            event_id=action.event_id,
            user_id=action.user_id,
            action=action.action.value,
            reason_code=action.reason_code,
            note=action.note,
            created_at=action.created_at,
        )

    def _staff_action(
        self,
        *,
        organization_id: uuid.UUID,
        user_id: uuid.UUID,
        event_id: uuid.UUID,
        action: EventActionType,
        target_status: EventStatus,
        payload: EventActionRequest,
        ip_address: str | None,
    ) -> Event:
        event = self.get_event(organization_id=organization_id, event_id=event_id)
        if event.status == target_status:
            return event
        if event.status in {EventStatus.RESOLVED, EventStatus.FALSE_POSITIVE}:
            raise ApiError(
                status_code=status.HTTP_409_CONFLICT,
                code="EVENT_STATUS_TERMINAL",
                message="Event status cannot be changed.",
            )
        if event.status not in {EventStatus.NEW, EventStatus.ACKNOWLEDGED}:
            raise ApiError(
                status_code=status.HTTP_409_CONFLICT,
                code="EVENT_STATUS_INVALID",
                message="Event status transition is invalid.",
            )
        now = utc_now()
        previous_status = event.status.value
        event.status = target_status
        if target_status == EventStatus.ACKNOWLEDGED:
            event.acknowledged_by_user_id = user_id
            event.acknowledged_at = now
        if target_status in {EventStatus.RESOLVED, EventStatus.FALSE_POSITIVE}:
            event.resolved_by_user_id = user_id
            event.resolved_at = now
            event.resolution_reason = payload.reason_code
        self.session.add(
            EventAction(
                organization_id=organization_id,
                event_id=event.id,
                user_id=user_id,
                action=action,
                reason_code=payload.reason_code,
                note=payload.note,
                created_at=now,
            )
        )
        audit_action = {
            EventActionType.ACKNOWLEDGED: "event_acknowledged",
            EventActionType.RESOLVED: "event_resolved",
            EventActionType.MARKED_FALSE_POSITIVE: "event_marked_false_positive",
        }[action]
        AuditService.record(
            self.session,
            organization_id=organization_id,
            user_id=user_id,
            actor_type="user",
            action=audit_action,
            entity_type="event",
            entity_id=event.id,
            ip_address=ip_address,
            metadata={"reason_code": payload.reason_code} if payload.reason_code else None,
        )
        self.session.commit()
        publish_event_updated(
            self.realtime_publisher,
            event=event,
            previous_status=previous_status,
            action=action.value,
            actor_user_id=user_id,
            action_timestamp=now,
        )
        return event

    def _existing_edge_event(self, edge_device_id: uuid.UUID, edge_event_id: str) -> Event | None:
        return self.session.scalar(
            self._base_event_query().where(
                Event.edge_device_id == edge_device_id,
                Event.edge_event_id == edge_event_id,
            )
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
        if camera is None or not camera.enabled or camera.deactivated_at is not None:
            raise ApiError(
                status_code=status.HTTP_404_NOT_FOUND,
                code="CAMERA_NOT_FOUND",
                message="Camera was not found.",
            )
        if camera.status == CameraStatus.DISABLED:
            raise ApiError(
                status_code=status.HTTP_409_CONFLICT,
                code="CAMERA_DISABLED",
                message="Camera is disabled.",
            )
        return camera

    def _get_zone_for_camera(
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

    def _get_edge_owned_event(self, *, device: EdgeDevice, event_id: uuid.UUID) -> Event:
        event = self.session.scalar(
            self._base_event_query().where(
                Event.id == event_id,
                Event.organization_id == device.organization_id,
                Event.edge_device_id == device.id,
            )
        )
        if event is None:
            raise ApiError(
                status_code=status.HTTP_404_NOT_FOUND,
                code="EVENT_NOT_FOUND",
                message="Event was not found.",
            )
        return event

    def _get_media(
        self,
        *,
        organization_id: uuid.UUID,
        event_id: uuid.UUID,
        media_id: uuid.UUID,
    ) -> EventMedia:
        media = self.session.scalar(
            select(EventMedia).where(
                EventMedia.id == media_id,
                EventMedia.organization_id == organization_id,
                EventMedia.event_id == event_id,
            )
        )
        if media is None:
            raise ApiError(
                status_code=status.HTTP_404_NOT_FOUND,
                code="EVENT_MEDIA_NOT_FOUND",
                message="Event media was not found.",
            )
        return media

    def _validate_media_upload(self, payload: EventMediaUploadCreateRequest) -> None:
        allowed = {
            "snapshot": (
                {"image/jpeg", "image/png", "image/webp"},
                self.settings.event_snapshot_max_bytes,
            ),
            "clip": ({"video/mp4"}, self.settings.event_clip_max_bytes),
        }
        content_types, max_bytes = allowed[payload.media_type]
        if payload.content_type not in content_types:
            raise ApiError(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                code="EVENT_MEDIA_CONTENT_TYPE_INVALID",
                message="Event media content type is not supported.",
            )
        if payload.expected_size_bytes > max_bytes:
            raise ApiError(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                code="EVENT_MEDIA_TOO_LARGE",
                message="Event media is too large.",
            )

    def _retention_expires_at(self, media_type: str) -> datetime:
        days = (
            self.settings.snapshot_retention_days
            if media_type == "snapshot"
            else self.settings.clip_retention_days
        )
        return utc_now() + timedelta(days=days)

    @staticmethod
    def _object_key(
        *,
        organization_id: uuid.UUID,
        event_id: uuid.UUID,
        media_id: uuid.UUID,
        content_type: str,
    ) -> str:
        extension = {
            "image/jpeg": "jpg",
            "image/png": "png",
            "image/webp": "webp",
            "video/mp4": "mp4",
        }[content_type]
        return f"organizations/{organization_id}/events/{event_id}/media/{media_id}.{extension}"

    @staticmethod
    def _base_event_query() -> Select[tuple[Event]]:
        return select(Event).options(
            selectinload(Event.media_items),
            selectinload(Event.actions),
        )

    def _event_query(self, organization_id: uuid.UUID) -> Select[tuple[Event]]:
        return self._base_event_query().where(Event.organization_id == organization_id)

    @staticmethod
    def _page[T](rows: list[T], limit: int) -> Page[T]:
        has_more = len(rows) > limit
        items = rows[:limit]
        next_cursor = None
        if has_more and items:
            last = items[-1]
            next_cursor = encode_cursor(created_at=last.created_at, item_id=last.id)  # type: ignore[attr-defined]
        return Page(items=items, next_cursor=next_cursor, has_more=has_more)
