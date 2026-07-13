from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import cast

from fastapi import status
from sqlalchemy import Select, and_, or_, select
from sqlalchemy.orm import Session, selectinload

from app.api.errors import ApiError
from app.api.pagination import CursorPayload, encode_cursor
from app.api.schemas.event import SUPPORTED_EVENT_TYPES
from app.api.schemas.notifications import (
    AlertRuleCreateRequest,
    AlertRuleResponse,
    AlertRuleUpdateRequest,
)
from app.db.enums import EventSeverity, EventType, UserStatus
from app.db.models import (
    AlertRule,
    AlertRuleCamera,
    AlertRuleRecipient,
    AlertRuleZone,
    Camera,
    User,
    Zone,
)
from app.services.audit import AuditService


def utc_now() -> datetime:
    return datetime.now(UTC)


@dataclass(slots=True)
class Page[T]:
    items: list[T]
    next_cursor: str | None
    has_more: bool


class AlertRuleService:
    def __init__(self, *, session: Session) -> None:
        self.session = session

    def create_rule(
        self,
        *,
        organization_id: uuid.UUID,
        actor_user_id: uuid.UUID,
        payload: AlertRuleCreateRequest,
        ip_address: str | None,
    ) -> AlertRule:
        self._validate_event_type(payload.event_type)
        cameras = self._load_cameras(organization_id, payload.camera_ids)
        zones = self._load_zones(
            organization_id=organization_id,
            zone_ids=payload.zone_ids,
            selected_camera_ids=set(payload.camera_ids),
        )
        recipients = self._load_recipients(
            organization_id=organization_id,
            recipient_ids=payload.recipient_user_ids,
            email_required="email" in payload.channels,
        )
        rule = AlertRule(
            organization_id=organization_id,
            name=payload.name,
            event_type=EventType(payload.event_type),
            minimum_severity=(
                None
                if payload.minimum_severity is None
                else EventSeverity(payload.minimum_severity)
            ),
            minimum_confidence=payload.minimum_confidence,
            cooldown_seconds=payload.cooldown_seconds,
            enabled=payload.enabled,
            channel_in_app="in_app" in payload.channels,
            channel_email="email" in payload.channels,
            created_by_user_id=actor_user_id,
            updated_by_user_id=actor_user_id,
        )
        rule.cameras = [AlertRuleCamera(camera_id=camera.id) for camera in cameras]
        rule.zones = [AlertRuleZone(zone_id=zone.id) for zone in zones]
        rule.recipients = [AlertRuleRecipient(user_id=recipient.id) for recipient in recipients]
        self.session.add(rule)
        self.session.flush()
        AuditService.record(
            self.session,
            organization_id=organization_id,
            user_id=actor_user_id,
            actor_type="user",
            action="alert_rule_created",
            entity_type="alert_rule",
            entity_id=rule.id,
            ip_address=ip_address,
            metadata={"event_type": rule.event_type.value},
        )
        self.session.commit()
        return self.get_rule(organization_id=organization_id, rule_id=rule.id)

    def list_rules(
        self,
        *,
        organization_id: uuid.UUID,
        limit: int,
        cursor: CursorPayload | None,
    ) -> Page[AlertRule]:
        query = self._query(organization_id)
        if cursor is not None:
            query = query.where(
                or_(
                    AlertRule.created_at < cursor.created_at,
                    and_(AlertRule.created_at == cursor.created_at, AlertRule.id < cursor.id),
                )
            )
        rows = list(
            self.session.scalars(
                query.order_by(AlertRule.created_at.desc(), AlertRule.id.desc()).limit(limit + 1)
            )
        )
        return self._page(rows, limit)

    def get_rule(self, *, organization_id: uuid.UUID, rule_id: uuid.UUID) -> AlertRule:
        rule = self.session.scalar(self._query(organization_id).where(AlertRule.id == rule_id))
        if rule is None:
            raise ApiError(
                status_code=status.HTTP_404_NOT_FOUND,
                code="ALERT_RULE_NOT_FOUND",
                message="Alert rule was not found.",
            )
        return rule

    def update_rule(
        self,
        *,
        organization_id: uuid.UUID,
        actor_user_id: uuid.UUID,
        rule_id: uuid.UUID,
        payload: AlertRuleUpdateRequest,
        ip_address: str | None,
    ) -> AlertRule:
        rule = self.get_rule(organization_id=organization_id, rule_id=rule_id)
        channels = payload.channels or self._channels(rule)
        if payload.name is not None:
            rule.name = payload.name
        if payload.minimum_severity is not None:
            rule.minimum_severity = EventSeverity(payload.minimum_severity)
        if payload.minimum_confidence is not None:
            rule.minimum_confidence = payload.minimum_confidence
        if payload.cooldown_seconds is not None:
            rule.cooldown_seconds = payload.cooldown_seconds
        if payload.enabled is not None:
            rule.enabled = payload.enabled
            rule.deactivated_at = None if payload.enabled else utc_now()
        if payload.channels is not None:
            rule.channel_in_app = "in_app" in payload.channels
            rule.channel_email = "email" in payload.channels
        if payload.camera_ids is not None:
            cameras = self._load_cameras(organization_id, payload.camera_ids)
            rule.cameras = [AlertRuleCamera(camera_id=camera.id) for camera in cameras]
        selected_camera_ids = (
            {link.camera_id for link in rule.cameras}
            if payload.camera_ids is None
            else set(payload.camera_ids)
        )
        if payload.zone_ids is not None:
            zones = self._load_zones(
                organization_id=organization_id,
                zone_ids=payload.zone_ids,
                selected_camera_ids=selected_camera_ids,
            )
            rule.zones = [AlertRuleZone(zone_id=zone.id) for zone in zones]
        if payload.recipient_user_ids is not None:
            recipients = self._load_recipients(
                organization_id=organization_id,
                recipient_ids=payload.recipient_user_ids,
                email_required="email" in channels,
            )
            rule.recipients = [AlertRuleRecipient(user_id=recipient.id) for recipient in recipients]
        rule.updated_by_user_id = actor_user_id
        AuditService.record(
            self.session,
            organization_id=organization_id,
            user_id=actor_user_id,
            actor_type="user",
            action="alert_rule_updated",
            entity_type="alert_rule",
            entity_id=rule.id,
            ip_address=ip_address,
            metadata={"event_type": rule.event_type.value},
        )
        self.session.commit()
        return self.get_rule(organization_id=organization_id, rule_id=rule.id)

    def set_enabled(
        self,
        *,
        organization_id: uuid.UUID,
        actor_user_id: uuid.UUID,
        rule_id: uuid.UUID,
        enabled: bool,
        ip_address: str | None,
    ) -> AlertRule:
        rule = self.get_rule(organization_id=organization_id, rule_id=rule_id)
        rule.enabled = enabled
        rule.deactivated_at = None if enabled else utc_now()
        rule.updated_by_user_id = actor_user_id
        AuditService.record(
            self.session,
            organization_id=organization_id,
            user_id=actor_user_id,
            actor_type="user",
            action="alert_rule_reactivated" if enabled else "alert_rule_deactivated",
            entity_type="alert_rule",
            entity_id=rule.id,
            ip_address=ip_address,
        )
        self.session.commit()
        return self.get_rule(organization_id=organization_id, rule_id=rule.id)

    @staticmethod
    def response(rule: AlertRule) -> AlertRuleResponse:
        return AlertRuleResponse(
            id=rule.id,
            name=rule.name,
            event_type=rule.event_type.value,
            minimum_severity=None if rule.minimum_severity is None else rule.minimum_severity.value,
            minimum_confidence=rule.minimum_confidence,
            cooldown_seconds=rule.cooldown_seconds,
            enabled=rule.enabled,
            camera_ids=[link.camera_id for link in rule.cameras],
            zone_ids=[link.zone_id for link in rule.zones],
            recipient_user_ids=[link.user_id for link in rule.recipients],
            channels=cast(list[object], AlertRuleService._channels(rule)),
            created_by_user_id=rule.created_by_user_id,
            updated_by_user_id=rule.updated_by_user_id,
            created_at=rule.created_at,
            updated_at=rule.updated_at,
            deactivated_at=rule.deactivated_at,
        )

    @staticmethod
    def _channels(rule: AlertRule) -> list[str]:
        channels: list[str] = []
        if rule.channel_in_app:
            channels.append("in_app")
        if rule.channel_email:
            channels.append("email")
        return channels

    def _load_cameras(
        self, organization_id: uuid.UUID, camera_ids: list[uuid.UUID]
    ) -> list[Camera]:
        if not camera_ids:
            return []
        cameras = list(
            self.session.scalars(
                select(Camera).where(
                    Camera.organization_id == organization_id,
                    Camera.id.in_(camera_ids),
                    Camera.deleted_at.is_(None),
                )
            )
        )
        if len(cameras) != len(camera_ids):
            raise self._validation_error("ALERT_RULE_CAMERA_INVALID", "Camera was not found.")
        return cameras

    def _load_zones(
        self,
        *,
        organization_id: uuid.UUID,
        zone_ids: list[uuid.UUID],
        selected_camera_ids: set[uuid.UUID],
    ) -> list[Zone]:
        if not zone_ids:
            return []
        zones = list(
            self.session.scalars(
                select(Zone).where(
                    Zone.organization_id == organization_id,
                    Zone.id.in_(zone_ids),
                    Zone.deleted_at.is_(None),
                )
            )
        )
        if len(zones) != len(zone_ids):
            raise self._validation_error("ALERT_RULE_ZONE_INVALID", "Zone was not found.")
        if selected_camera_ids and any(zone.camera_id not in selected_camera_ids for zone in zones):
            raise self._validation_error(
                "ALERT_RULE_ZONE_CAMERA_MISMATCH",
                "Zone must belong to one of the selected cameras.",
            )
        return zones

    def _load_recipients(
        self,
        *,
        organization_id: uuid.UUID,
        recipient_ids: list[uuid.UUID],
        email_required: bool,
    ) -> list[User]:
        recipients = list(
            self.session.scalars(
                select(User).where(
                    User.organization_id == organization_id,
                    User.id.in_(recipient_ids),
                    User.status == UserStatus.ACTIVE,
                    User.deleted_at.is_(None),
                )
            )
        )
        if len(recipients) != len(recipient_ids):
            raise self._validation_error(
                "ALERT_RULE_RECIPIENT_INVALID",
                "Recipient was not found.",
            )
        if email_required and any("@" not in recipient.email for recipient in recipients):
            raise self._validation_error(
                "ALERT_RULE_RECIPIENT_EMAIL_INVALID",
                "Email notifications require recipients with valid email addresses.",
            )
        return recipients

    @staticmethod
    def _validate_event_type(event_type: str) -> None:
        if event_type not in SUPPORTED_EVENT_TYPES:
            raise AlertRuleService._validation_error(
                "ALERT_RULE_EVENT_TYPE_UNSUPPORTED",
                "Event type is not supported.",
            )

    @staticmethod
    def _validation_error(code: str, message: str) -> ApiError:
        return ApiError(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            code=code,
            message=message,
        )

    @staticmethod
    def _query(organization_id: uuid.UUID) -> Select[tuple[AlertRule]]:
        return (
            select(AlertRule)
            .where(AlertRule.organization_id == organization_id, AlertRule.deleted_at.is_(None))
            .options(
                selectinload(AlertRule.cameras),
                selectinload(AlertRule.zones),
                selectinload(AlertRule.recipients),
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
