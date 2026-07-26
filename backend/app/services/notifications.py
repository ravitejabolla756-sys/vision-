from __future__ import annotations

import base64
import hashlib
import hmac
import random
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, cast

from fastapi import status
from redis import Redis
from redis.exceptions import RedisError
from sqlalchemy import Select, and_, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.api.errors import ApiError
from app.api.pagination import CursorPayload, encode_cursor
from app.api.schemas.notifications import (
    EventSummaryResponse,
    NotificationDeliveryResponse,
    NotificationResponse,
)
from app.core.config import Settings
from app.db.enums import (
    EventSeverity,
    EventType,
    NotificationChannel,
    NotificationDeliveryStatus,
    NotificationEvaluationStatus,
    NotificationReadStatus,
    ProviderWebhookProcessingStatus,
    UserStatus,
)
from app.db.models import (
    AlertRule,
    AlertRuleRecipient,
    Event,
    Notification,
    NotificationDelivery,
    NotificationEvaluation,
    NotificationSuppression,
    ProviderWebhookEvent,
    User,
)
from app.services.email import (
    PermanentEmailProviderError,
    TransientEmailProviderError,
    build_event_email,
    get_email_provider,
    mask_email,
)
from app.services.realtime import (
    RealtimePublisher,
    publish_notification_created,
    publish_notification_updated,
)

SEVERITY_RANK = {
    EventSeverity.LOW: 1,
    EventSeverity.MEDIUM: 2,
    EventSeverity.HIGH: 3,
    EventSeverity.CRITICAL: 4,
}


def utc_now() -> datetime:
    return datetime.now(UTC)


@dataclass(slots=True)
class Page[T]:
    items: list[T]
    next_cursor: str | None
    has_more: bool


class NotificationService:
    def __init__(
        self,
        *,
        session: Session,
        settings: Settings,
        realtime_publisher: RealtimePublisher | None = None,
        redis_client: Redis | None = None,
        worker_id: str | None = None,
    ) -> None:
        self.session = session
        self.settings = settings
        self.realtime_publisher = realtime_publisher
        self.redis_client = redis_client
        self.worker_id = worker_id or f"worker-{uuid.uuid4()}"
        from app.services.storage import S3ObjectStorage

        self.storage = S3ObjectStorage(settings=settings)

    def create_evaluation_for_event(self, event: Event) -> None:
        self.session.add(
            NotificationEvaluation(
                organization_id=event.organization_id,
                event_id=event.id,
                status=NotificationEvaluationStatus.PENDING,
                next_attempt_at=utc_now(),
            )
        )

    def process_due_evaluations(self, *, limit: int | None = None) -> int:
        jobs = self._claim_evaluations(limit or self.settings.notification_worker_batch_size)
        for job in jobs:
            self._process_evaluation(job)
        return len(jobs)

    def process_due_deliveries(self, *, limit: int | None = None) -> int:
        deliveries = self._claim_deliveries(limit or self.settings.notification_worker_batch_size)
        for delivery in deliveries:
            self._process_delivery(delivery)
        return len(deliveries)

    def list_notifications(
        self,
        *,
        organization_id: uuid.UUID,
        recipient_user_id: uuid.UUID,
        limit: int,
        cursor: CursorPayload | None,
        unread_only: bool,
        event_type: str | None,
        severity: EventSeverity | None,
    ) -> Page[Notification]:
        query = self._notification_query(organization_id, recipient_user_id)
        if unread_only:
            query = query.where(Notification.read_at.is_(None))
        if severity is not None:
            query = query.where(Notification.severity == severity)
        if event_type is not None:
            query = query.join(Notification.event).where(Event.event_type == event_type)
        if cursor is not None:
            query = query.where(
                or_(
                    Notification.created_at < cursor.created_at,
                    and_(
                        Notification.created_at == cursor.created_at,
                        Notification.id < cursor.id,
                    ),
                )
            )
        rows = list(
            self.session.scalars(
                query.order_by(Notification.created_at.desc(), Notification.id.desc()).limit(
                    limit + 1
                )
            )
        )
        return self._page(rows, limit)

    def unread_count(self, *, organization_id: uuid.UUID, recipient_user_id: uuid.UUID) -> int:
        return int(
            self.session.scalar(
                select(func.count(Notification.id)).where(
                    Notification.organization_id == organization_id,
                    Notification.recipient_user_id == recipient_user_id,
                    Notification.read_at.is_(None),
                )
            )
            or 0
        )

    def get_notification(
        self,
        *,
        organization_id: uuid.UUID,
        recipient_user_id: uuid.UUID,
        notification_id: uuid.UUID,
    ) -> Notification:
        notification = self.session.scalar(
            self._notification_query(organization_id, recipient_user_id).where(
                Notification.id == notification_id
            )
        )
        if notification is None:
            raise ApiError(
                status_code=status.HTTP_404_NOT_FOUND,
                code="NOTIFICATION_NOT_FOUND",
                message="Notification was not found.",
            )
        return notification

    def mark_read(
        self,
        *,
        organization_id: uuid.UUID,
        recipient_user_id: uuid.UUID,
        notification_id: uuid.UUID,
    ) -> Notification:
        notification = self.get_notification(
            organization_id=organization_id,
            recipient_user_id=recipient_user_id,
            notification_id=notification_id,
        )
        if notification.read_at is None:
            notification.read_at = utc_now()
            notification.status = NotificationReadStatus.READ
            self.session.commit()
            publish_notification_updated(self.realtime_publisher, notification=notification)
        return notification

    def mark_all_read(self, *, organization_id: uuid.UUID, recipient_user_id: uuid.UUID) -> int:
        notifications = list(
            self.session.scalars(
                self._notification_query(organization_id, recipient_user_id).where(
                    Notification.read_at.is_(None)
                )
            )
        )
        now = utc_now()
        for notification in notifications:
            notification.read_at = now
            notification.status = NotificationReadStatus.READ
        self.session.commit()
        for notification in notifications:
            publish_notification_updated(self.realtime_publisher, notification=notification)
        return len(notifications)

    def list_deliveries(
        self, *, organization_id: uuid.UUID, limit: int
    ) -> list[NotificationDelivery]:
        return list(
            self.session.scalars(
                select(NotificationDelivery)
                .join(NotificationDelivery.notification)
                .options(
                    selectinload(NotificationDelivery.notification).selectinload(
                        Notification.event
                    ),
                    selectinload(NotificationDelivery.notification).selectinload(
                        Notification.recipient_user
                    ),
                )
                .where(NotificationDelivery.organization_id == organization_id)
                .order_by(NotificationDelivery.created_at.desc())
                .limit(limit)
            )
        )

    def process_resend_webhook(
        self,
        *,
        raw_body: bytes,
        headers: dict[str, str],
    ) -> None:
        if not self.settings.resend_webhook_secret:
            raise ApiError(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                code="WEBHOOK_NOT_CONFIGURED",
                message="Webhook is not configured.",
            )
        if not verify_resend_signature(
            secret=self.settings.resend_webhook_secret,
            raw_body=raw_body,
            headers=headers,
        ):
            raise ApiError(
                status_code=status.HTTP_401_UNAUTHORIZED,
                code="WEBHOOK_SIGNATURE_INVALID",
                message="Webhook signature is invalid.",
            )
        import json

        payload = json.loads(raw_body.decode("utf-8"))
        event_id = str(payload.get("id") or payload.get("event_id") or "")
        event_type = str(payload.get("type") or "")
        if not event_id:
            raise ApiError(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                code="WEBHOOK_EVENT_ID_MISSING",
                message="Webhook event ID is missing.",
            )
        existing = self.session.scalar(
            select(ProviderWebhookEvent).where(ProviderWebhookEvent.provider_event_id == event_id)
        )
        if existing is not None:
            return
        received_at = utc_now()
        processing_status = ProviderWebhookProcessingStatus.IGNORED
        provider_message_id = _resend_email_id(payload)
        delivery = None
        if provider_message_id is not None:
            delivery = self.session.scalar(
                select(NotificationDelivery).where(
                    NotificationDelivery.provider_message_id == provider_message_id,
                    NotificationDelivery.channel == NotificationChannel.EMAIL,
                )
            )
        if delivery is not None:
            mapped = _webhook_delivery_status(event_type)
            if mapped is not None:
                delivery.provider_event_status = event_type[:100]
                delivery.status = mapped
                if mapped == NotificationDeliveryStatus.DELIVERED:
                    delivery.delivered_at = received_at
                if mapped == NotificationDeliveryStatus.FAILED:
                    delivery.failed_at = received_at
                processing_status = ProviderWebhookProcessingStatus.PROCESSED
        self.session.add(
            ProviderWebhookEvent(
                provider_event_id=event_id,
                provider_type="resend",
                processing_status=processing_status,
                received_at=received_at,
                processed_at=received_at,
            )
        )
        self.session.commit()

    def _claim_evaluations(self, limit: int) -> list[NotificationEvaluation]:
        now = utc_now()
        stale_before = now - timedelta(seconds=self.settings.notification_worker_lease_seconds)
        query = (
            select(NotificationEvaluation)
            .where(
                NotificationEvaluation.status.in_(
                    [NotificationEvaluationStatus.PENDING, NotificationEvaluationStatus.RETRY]
                ),
                NotificationEvaluation.next_attempt_at <= now,
                or_(
                    NotificationEvaluation.locked_at.is_(None),
                    NotificationEvaluation.locked_at < stale_before,
                ),
            )
            .order_by(NotificationEvaluation.created_at.asc())
            .limit(limit)
            .with_for_update(skip_locked=True)
        )
        jobs = list(self.session.scalars(query))
        for job in jobs:
            job.status = NotificationEvaluationStatus.PROCESSING
            job.locked_at = now
            job.locked_by = self.worker_id
            job.attempt_count += 1
        self.session.commit()
        return jobs

    def _process_evaluation(self, job: NotificationEvaluation) -> None:
        current_job = self.session.get(NotificationEvaluation, job.id)
        if current_job is None:
            return
        try:
            event = self.session.scalar(
                select(Event)
                .options(
                    selectinload(Event.camera),
                    selectinload(Event.zone),
                    selectinload(Event.media_items),
                )
                .where(
                    Event.id == current_job.event_id,
                    Event.organization_id == current_job.organization_id,
                )
            )
            if event is None:
                current_job.status = NotificationEvaluationStatus.FAILED
                current_job.last_error_code = "event_not_found"
                current_job.completed_at = utc_now()
                self.session.commit()
                return

            # If Gemini API key is configured, analyze the snapshot
            import logging

            notification_logger = logging.getLogger(__name__)
            if self.settings.gemini_api_key:
                import urllib.request

                from app.db.enums import MediaType, MediaUploadStatus
                from app.services.gemini import get_gemini_service

                gemini_service = get_gemini_service(self.settings)

                # Look for an uploaded snapshot
                snapshot_item = None
                for media in event.media_items:
                    if (
                        media.media_type == MediaType.SNAPSHOT
                        and media.upload_status == MediaUploadStatus.UPLOADED
                    ):
                        snapshot_item = media
                        break

                if snapshot_item:
                    try:
                        presigned_url = self.storage.presigned_get(
                            key=snapshot_item.storage_key,
                            expires_in_seconds=300,
                        )
                        req = urllib.request.Request(presigned_url)
                        with urllib.request.urlopen(req, timeout=10.0) as response:
                            img_bytes = response.read()

                        description = gemini_service.analyze_snapshot(
                            event_type=event.event_type.value,
                            image_bytes=img_bytes,
                            mime_type=snapshot_item.content_type or "image/jpeg",
                        )

                        # Store in event metadata
                        if event.event_metadata is None:
                            event.event_metadata = {}
                        meta_copy = dict(event.event_metadata)
                        meta_copy["ai_description"] = description
                        event.event_metadata = meta_copy
                        self.session.add(event)
                        self.session.flush()
                    except Exception as exc:
                        notification_logger.error(f"Gemini enrichment failed: {str(exc)}")

            for rule in self._matching_rules(event):
                self._create_notifications_for_rule(event=event, rule=rule)
            current_job.status = NotificationEvaluationStatus.COMPLETED
            current_job.completed_at = utc_now()
            current_job.locked_at = None
            current_job.locked_by = None
            current_job.last_error_code = None
            self.session.commit()
        except Exception:
            self.session.rollback()
            retry_job = self.session.get(NotificationEvaluation, current_job.id)
            if retry_job is None:
                return
            retry_job.status = (
                NotificationEvaluationStatus.FAILED
                if retry_job.attempt_count >= self.settings.notification_max_attempts
                else NotificationEvaluationStatus.RETRY
            )
            retry_job.locked_at = None
            retry_job.locked_by = None
            retry_job.last_error_code = "evaluation_error"
            retry_job.next_attempt_at = utc_now() + self._retry_delay(retry_job.attempt_count)
            self.session.commit()

    def _matching_rules(self, event: Event) -> list[AlertRule]:
        rules = list(
            self.session.scalars(
                select(AlertRule)
                .options(
                    selectinload(AlertRule.cameras),
                    selectinload(AlertRule.zones),
                    selectinload(AlertRule.recipients).selectinload(AlertRuleRecipient.user),
                )
                .where(
                    AlertRule.organization_id == event.organization_id,
                    AlertRule.event_type == event.event_type,
                    AlertRule.enabled.is_(True),
                    AlertRule.deleted_at.is_(None),
                )
            )
        )
        return [rule for rule in rules if self._rule_matches_event(rule, event)]

    def _rule_matches_event(self, rule: AlertRule, event: Event) -> bool:
        if rule.minimum_confidence is not None and event.confidence < rule.minimum_confidence:
            return False
        if (
            rule.minimum_severity is not None
            and SEVERITY_RANK[event.severity] < SEVERITY_RANK[rule.minimum_severity]
        ):
            return False
        camera_ids = {link.camera_id for link in rule.cameras}
        if camera_ids and event.camera_id not in camera_ids:
            return False
        zone_ids = {link.zone_id for link in rule.zones}
        if zone_ids and event.zone_id not in zone_ids:
            return False
        return True

    def _create_notifications_for_rule(self, *, event: Event, rule: AlertRule) -> None:
        channels: list[NotificationChannel] = []
        if rule.channel_in_app:
            channels.append(NotificationChannel.IN_APP)
        if rule.channel_email:
            channels.append(NotificationChannel.EMAIL)
        for recipient_link in rule.recipients:
            recipient = recipient_link.user
            if recipient.status != UserStatus.ACTIVE or recipient.deleted_at is not None:
                continue
            for channel in channels:
                if self._cooldown_suppressed(
                    event=event, rule=rule, recipient=recipient, channel=channel
                ):
                    self._record_suppression(
                        event=event,
                        rule=rule,
                        recipient=recipient,
                        channel=channel,
                        reason_code="cooldown",
                    )
                    continue
                notification = self._create_notification(
                    event=event, rule=rule, recipient=recipient
                )
                self._create_delivery(notification=notification, channel=channel)

    def _create_notification(
        self, *, event: Event, rule: AlertRule, recipient: User
    ) -> Notification:
        key = f"notification:{event.id}:{rule.id}:{recipient.id}"
        existing = self.session.scalar(
            select(Notification).where(
                Notification.organization_id == event.organization_id,
                Notification.event_id == event.id,
                Notification.alert_rule_id == rule.id,
                Notification.recipient_user_id == recipient.id,
            )
        )
        if existing is not None:
            return existing
        camera_name = event.camera.name if event.camera is not None else "camera"
        ai_desc = ""
        if event.event_metadata and "ai_description" in event.event_metadata:
            desc_val = event.event_metadata["ai_description"]
            ai_desc = f": {desc_val}"

        if event.event_type == EventType.FIRE:
            title_text = "Fire detected"
            body_text = f"Fire detected at {camera_name}{ai_desc}"
        elif event.event_type == EventType.FIGHT:
            title_text = "Possible fight detected"
            body_text = f"Possible fight detected at {camera_name}{ai_desc}"
        elif event.event_type == EventType.FALL:
            title_text = "Possible fall detected"
            body_text = f"Possible fall detected at {camera_name}{ai_desc}"
        elif event.event_type == EventType.INTRUSION:
            title_text = "Restricted-zone intrusion"
            body_text = f"Restricted-zone intrusion at {camera_name}{ai_desc}"
        elif event.event_type == EventType.CROWD:
            title_text = "Crowd threshold exceeded"
            body_text = f"Crowd threshold exceeded at {camera_name}{ai_desc}"
        else:
            cleaned_val = event.event_type.value.replace("_", " ")
            title_text = f"VisionGuard {cleaned_val} event"
            body_text = f"VisionGuard detected an event that requires staff review{ai_desc}."

        notification = Notification(
            organization_id=event.organization_id,
            event_id=event.id,
            alert_rule_id=rule.id,
            recipient_user_id=recipient.id,
            title=title_text,
            body=body_text,
            severity=event.severity,
            status=NotificationReadStatus.UNREAD,
            idempotency_key=key,
        )
        self.session.add(notification)
        try:
            self.session.flush()
        except IntegrityError:
            self.session.rollback()
            existing = self.session.scalar(
                select(Notification).where(
                    Notification.organization_id == event.organization_id,
                    Notification.event_id == event.id,
                    Notification.alert_rule_id == rule.id,
                    Notification.recipient_user_id == recipient.id,
                )
            )
            if existing is None:
                raise
            return existing
        publish_notification_created(self.realtime_publisher, notification=notification)
        return notification

    def _create_delivery(self, *, notification: Notification, channel: NotificationChannel) -> None:
        key = f"delivery:{notification.id}:{channel.value}"
        existing = self.session.scalar(
            select(NotificationDelivery).where(
                NotificationDelivery.organization_id == notification.organization_id,
                NotificationDelivery.idempotency_key == key,
            )
        )
        if existing is not None:
            return
        now = utc_now()
        status_value = (
            NotificationDeliveryStatus.DELIVERED
            if channel == NotificationChannel.IN_APP
            else NotificationDeliveryStatus.QUEUED
        )
        self.session.add(
            NotificationDelivery(
                organization_id=notification.organization_id,
                notification_id=notification.id,
                channel=channel,
                status=status_value,
                next_attempt_at=now,
                provider_name="local" if channel == NotificationChannel.IN_APP else None,
                delivered_at=now if channel == NotificationChannel.IN_APP else None,
                idempotency_key=key,
            )
        )

    def _claim_deliveries(self, limit: int) -> list[NotificationDelivery]:
        now = utc_now()
        stale_before = now - timedelta(seconds=self.settings.notification_worker_lease_seconds)
        deliveries = list(
            self.session.scalars(
                select(NotificationDelivery)
                .options(
                    selectinload(NotificationDelivery.notification).selectinload(
                        Notification.event
                    ),
                    selectinload(NotificationDelivery.notification).selectinload(
                        Notification.recipient_user
                    ),
                )
                .where(
                    NotificationDelivery.channel == NotificationChannel.EMAIL,
                    NotificationDelivery.status.in_(
                        [NotificationDeliveryStatus.QUEUED, NotificationDeliveryStatus.FAILED]
                    ),
                    NotificationDelivery.next_attempt_at <= now,
                    or_(
                        NotificationDelivery.locked_at.is_(None),
                        NotificationDelivery.locked_at < stale_before,
                    ),
                )
                .order_by(NotificationDelivery.created_at.asc())
                .limit(limit)
                .with_for_update(skip_locked=True)
            )
        )
        for delivery in deliveries:
            delivery.status = NotificationDeliveryStatus.PROCESSING
            delivery.locked_at = now
            delivery.locked_by = self.worker_id
            delivery.attempt_count += 1
        self.session.commit()
        return deliveries

    def _process_delivery(self, delivery: NotificationDelivery) -> None:
        current_delivery = self.session.get(NotificationDelivery, delivery.id)
        if current_delivery is None or current_delivery.channel != NotificationChannel.EMAIL:
            return
        try:
            notification = current_delivery.notification
            recipient = notification.recipient_user
            provider = get_email_provider(self.settings)
            result = provider.send(
                build_event_email(
                    settings=self.settings,
                    notification=notification,
                    recipient_email=recipient.email,
                )
            )
            now = utc_now()
            current_delivery.provider_name = result.provider_name
            current_delivery.provider_message_id = result.provider_message_id
            current_delivery.status = (
                NotificationDeliveryStatus.DELIVERED
                if result.status == "delivered"
                else NotificationDeliveryStatus.SENT
            )
            current_delivery.sent_at = now
            if current_delivery.status == NotificationDeliveryStatus.DELIVERED:
                current_delivery.delivered_at = now
            current_delivery.locked_at = None
            current_delivery.locked_by = None
            current_delivery.last_error_code = None
            self.session.commit()
        except TransientEmailProviderError as exc:
            self._mark_delivery_failed(current_delivery.id, exc.code, permanent=False)
        except PermanentEmailProviderError as exc:
            self._mark_delivery_failed(current_delivery.id, exc.code, permanent=True)

    def _mark_delivery_failed(
        self, delivery_id: uuid.UUID, error_code: str, *, permanent: bool
    ) -> None:
        self.session.rollback()
        delivery = self.session.get(NotificationDelivery, delivery_id)
        if delivery is None:
            return
        delivery.locked_at = None
        delivery.locked_by = None
        delivery.last_error_code = error_code[:100]
        delivery.failed_at = utc_now()
        if permanent or delivery.attempt_count >= self.settings.notification_max_attempts:
            delivery.status = NotificationDeliveryStatus.FAILED
        else:
            delivery.status = NotificationDeliveryStatus.QUEUED
            delivery.next_attempt_at = utc_now() + self._retry_delay(delivery.attempt_count)
        self.session.commit()

    def _cooldown_suppressed(
        self,
        *,
        event: Event,
        rule: AlertRule,
        recipient: User,
        channel: NotificationChannel,
    ) -> bool:
        if rule.cooldown_seconds <= 0:
            return False
        key = self._cooldown_key(event=event, rule=rule, recipient=recipient, channel=channel)
        if self.redis_client is not None:
            try:
                created = self.redis_client.set(key, "1", nx=True, ex=rule.cooldown_seconds)
                if created:
                    return False
                return True
            except RedisError:
                pass
        since = utc_now() - timedelta(seconds=rule.cooldown_seconds)
        existing = self.session.scalar(
            select(NotificationDelivery.id)
            .join(NotificationDelivery.notification)
            .where(
                Notification.organization_id == event.organization_id,
                Notification.alert_rule_id == rule.id,
                Notification.recipient_user_id == recipient.id,
                NotificationDelivery.channel == channel,
                NotificationDelivery.created_at >= since,
            )
            .limit(1)
        )
        return existing is not None

    @staticmethod
    def _cooldown_key(
        *,
        event: Event,
        rule: AlertRule,
        recipient: User,
        channel: NotificationChannel,
    ) -> str:
        zone = str(event.zone_id) if event.zone_id is not None else "none"
        return (
            f"visionguard:notification-cooldown:{event.organization_id}:{rule.id}:"
            f"{recipient.id}:{channel.value}:{event.event_type.value}:{event.camera_id}:{zone}"
        )

    def _record_suppression(
        self,
        *,
        event: Event,
        rule: AlertRule,
        recipient: User,
        channel: NotificationChannel,
        reason_code: str,
    ) -> None:
        key = f"suppression:{event.id}:{rule.id}:{recipient.id}:{channel.value}:{reason_code}"
        existing = self.session.scalar(
            select(NotificationSuppression.id).where(
                NotificationSuppression.organization_id == event.organization_id,
                NotificationSuppression.idempotency_key == key,
            )
        )
        if existing is not None:
            return
        self.session.add(
            NotificationSuppression(
                organization_id=event.organization_id,
                event_id=event.id,
                alert_rule_id=rule.id,
                recipient_user_id=recipient.id,
                channel=channel,
                reason_code=reason_code,
                idempotency_key=key,
            )
        )

    def _retry_delay(self, attempt_count: int) -> timedelta:
        base = self.settings.notification_retry_base_seconds
        jitter = random.randint(0, max(1, base))
        return timedelta(seconds=min(base * (2 ** max(0, attempt_count - 1)) + jitter, 3600))

    @staticmethod
    def response(notification: Notification) -> NotificationResponse:
        event = notification.event
        return NotificationResponse(
            id=notification.id,
            event_id=notification.event_id,
            alert_rule_id=notification.alert_rule_id,
            title=notification.title,
            body=notification.body,
            severity=cast(Any, notification.severity.value),
            status="read" if notification.read_at is not None else "unread",
            read_at=notification.read_at,
            created_at=notification.created_at,
            event=EventSummaryResponse(
                id=event.id,
                event_type=cast(Any, event.event_type.value),
                severity=cast(Any, event.severity.value),
                camera_id=event.camera_id,
                camera_name=event.camera.name if event.camera is not None else None,
                zone_id=event.zone_id,
                occurred_at=event.occurred_at,
            ),
        )

    @staticmethod
    def delivery_response(delivery: NotificationDelivery) -> NotificationDeliveryResponse:
        notification = delivery.notification
        recipient = notification.recipient_user
        return NotificationDeliveryResponse(
            id=delivery.id,
            notification_id=notification.id,
            event_id=notification.event_id,
            alert_rule_id=notification.alert_rule_id,
            recipient_user_id=notification.recipient_user_id,
            recipient_email_masked=mask_email(recipient.email),
            channel=cast(Any, delivery.channel.value),
            status=cast(Any, delivery.status.value),
            attempt_count=delivery.attempt_count,
            provider_name=delivery.provider_name,
            provider_message_id=delivery.provider_message_id,
            provider_event_status=delivery.provider_event_status,
            last_error_code=delivery.last_error_code,
            sent_at=delivery.sent_at,
            delivered_at=delivery.delivered_at,
            failed_at=delivery.failed_at,
            created_at=delivery.created_at,
        )

    @staticmethod
    def _notification_query(
        organization_id: uuid.UUID, recipient_user_id: uuid.UUID
    ) -> Select[tuple[Notification]]:
        return (
            select(Notification)
            .options(selectinload(Notification.event).selectinload(Event.camera))
            .where(
                Notification.organization_id == organization_id,
                Notification.recipient_user_id == recipient_user_id,
            )
        )

    @staticmethod
    def _page[T](rows: list[T], limit: int) -> Page[T]:
        has_more = len(rows) > limit
        items = rows[:limit]
        next_cursor = None
        if has_more and items:
            last = items[-1]
            next_cursor = encode_cursor(created_at=last.created_at, item_id=last.id)  # type: ignore[attr-defined]
        return Page(items=items, next_cursor=next_cursor, has_more=has_more)


def _webhook_delivery_status(event_type: str) -> NotificationDeliveryStatus | None:
    if event_type in {"email.sent"}:
        return NotificationDeliveryStatus.SENT
    if event_type in {"email.delivered"}:
        return NotificationDeliveryStatus.DELIVERED
    if event_type in {"email.bounced", "email.complained", "email.failed"}:
        return NotificationDeliveryStatus.FAILED
    return None


def _resend_email_id(payload: dict[str, Any]) -> str | None:
    data = payload.get("data")
    if not isinstance(data, dict):
        return None
    value = data.get("email_id") or data.get("id")
    return str(value) if value else None


def verify_resend_signature(
    *,
    secret: str,
    raw_body: bytes,
    headers: dict[str, str],
) -> bool:
    signature = headers.get("svix-signature") or headers.get("resend-signature")
    timestamp = headers.get("svix-timestamp")
    webhook_id = headers.get("svix-id")
    if not signature or not timestamp or not webhook_id:
        return False
    signed = b".".join([webhook_id.encode(), timestamp.encode(), raw_body])
    raw_secret = secret.removeprefix("whsec_")
    try:
        secret_bytes = base64.b64decode(raw_secret)
    except ValueError:
        secret_bytes = secret.encode()
    digest = hmac.new(secret_bytes, signed, hashlib.sha256).digest()
    digest_b64 = base64.b64encode(digest).decode()
    digest_hex = digest.hex()
    candidates: list[str] = []
    for part in signature.replace(" ", ",").split(","):
        value = part.strip()
        if not value or value == "v1":
            continue
        candidates.append(value.removeprefix("v1,").removeprefix("v1="))
    return any(
        hmac.compare_digest(candidate, digest_b64) or hmac.compare_digest(candidate, digest_hex)
        for candidate in candidates
    )
