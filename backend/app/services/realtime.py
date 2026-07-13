from __future__ import annotations

import asyncio
import json
import logging
import uuid
from collections import defaultdict
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, Protocol, cast

from fastapi import WebSocket
from pydantic import ValidationError
from redis import Redis
from redis.asyncio import Redis as AsyncRedis
from redis.exceptions import RedisError
from sqlalchemy.orm import Session

from app.api.schemas.realtime import RealtimeMessage, RealtimeMessageType
from app.core.config import Settings
from app.db.models import Event, EventMedia, MetricBucket, Notification, User
from app.services.auth import AuthService

logger = logging.getLogger(__name__)

WS_CLOSE_POLICY_VIOLATION = 1008
WS_CLOSE_TRY_AGAIN_LATER = 1013


def utc_now() -> datetime:
    return datetime.now(UTC)


def utc_iso(value: datetime | None) -> str | None:
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=UTC)
    return value.astimezone(UTC).isoformat().replace("+00:00", "Z")


class RealtimePublishError(RuntimeError):
    pass


@dataclass(slots=True)
class ParsedRealtimePayload:
    message: RealtimeMessage
    user_id: uuid.UUID | None = None


def json_dumps(value: dict[str, Any]) -> str:
    return json.dumps(value, separators=(",", ":"), sort_keys=True)


def parse_realtime_payload(raw: str) -> ParsedRealtimePayload:
    loaded = json.loads(raw)
    if isinstance(loaded, dict) and loaded.get("scope") == "user":
        user_id = uuid.UUID(str(loaded["user_id"]))
        return ParsedRealtimePayload(
            user_id=user_id,
            message=RealtimeMessage.model_validate(loaded["message"]),
        )
    return ParsedRealtimePayload(message=RealtimeMessage.model_validate(loaded))


class RealtimePublisher(Protocol):
    def publish(self, *, organization_id: uuid.UUID, message: RealtimeMessage) -> None: ...

    def publish_user(
        self, *, organization_id: uuid.UUID, user_id: uuid.UUID, message: RealtimeMessage
    ) -> None: ...


class RealtimeBroker(RealtimePublisher, Protocol):
    def is_available(self) -> bool: ...


@dataclass(slots=True, eq=False)
class RealtimeConnection:
    websocket: WebSocket
    organization_id: uuid.UUID
    user_id: uuid.UUID
    queue: asyncio.Queue[RealtimeMessage]


class RealtimeConnectionManager:
    def __init__(self, *, max_connections_per_user: int, queue_size: int) -> None:
        self.max_connections_per_user = max_connections_per_user
        self.queue_size = queue_size
        self._connections: dict[uuid.UUID, dict[uuid.UUID, set[RealtimeConnection]]] = defaultdict(
            lambda: defaultdict(set)
        )
        self._lock = asyncio.Lock()

    async def add(
        self,
        *,
        websocket: WebSocket,
        organization_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> RealtimeConnection:
        async with self._lock:
            user_connections = self._connections[organization_id][user_id]
            if len(user_connections) >= self.max_connections_per_user:
                raise RealtimePublishError("Maximum WebSocket connections reached.")
            connection = RealtimeConnection(
                websocket=websocket,
                organization_id=organization_id,
                user_id=user_id,
                queue=asyncio.Queue(maxsize=self.queue_size),
            )
            user_connections.add(connection)
            return connection

    async def remove(self, connection: RealtimeConnection) -> None:
        async with self._lock:
            user_connections = self._connections.get(connection.organization_id, {}).get(
                connection.user_id
            )
            if user_connections is None:
                return
            user_connections.discard(connection)
            if not user_connections:
                self._connections[connection.organization_id].pop(connection.user_id, None)
            if not self._connections.get(connection.organization_id):
                self._connections.pop(connection.organization_id, None)

    async def broadcast_local(
        self, *, organization_id: uuid.UUID, message: RealtimeMessage
    ) -> None:
        disconnected: list[RealtimeConnection] = []
        async with self._lock:
            connections = [
                connection
                for user_connections in self._connections.get(organization_id, {}).values()
                for connection in user_connections
            ]
        for connection in connections:
            try:
                connection.queue.put_nowait(message)
            except asyncio.QueueFull:
                disconnected.append(connection)
        for connection in disconnected:
            await self.close_slow_connection(connection)

    async def send_user_local(
        self,
        *,
        organization_id: uuid.UUID,
        user_id: uuid.UUID,
        message: RealtimeMessage,
    ) -> None:
        disconnected: list[RealtimeConnection] = []
        async with self._lock:
            connections = list(self._connections.get(organization_id, {}).get(user_id, set()))
        for connection in connections:
            try:
                connection.queue.put_nowait(message)
            except asyncio.QueueFull:
                disconnected.append(connection)
        for connection in disconnected:
            await self.close_slow_connection(connection)

    async def close_slow_connection(self, connection: RealtimeConnection) -> None:
        await self.remove(connection)
        try:
            await connection.websocket.close(code=WS_CLOSE_TRY_AGAIN_LATER)
        except RuntimeError:
            pass

    async def disconnect_all(self) -> None:
        async with self._lock:
            connections = [
                connection
                for organization_connections in self._connections.values()
                for user_connections in organization_connections.values()
                for connection in user_connections
            ]
            self._connections.clear()
        for connection in connections:
            try:
                await connection.websocket.close(code=1001)
            except RuntimeError:
                pass

    async def connection_count(self, *, organization_id: uuid.UUID, user_id: uuid.UUID) -> int:
        async with self._lock:
            return len(self._connections.get(organization_id, {}).get(user_id, set()))


@dataclass(slots=True)
class RedisRealtimeBroker:
    settings: Settings
    manager: RealtimeConnectionManager
    _subscriber: AsyncRedis | None = None
    _publisher: Redis | None = None
    _task: asyncio.Task[None] | None = None
    _healthy: bool = False

    async def start(self) -> None:
        if not self.settings.realtime_enabled:
            return
        self._subscriber = AsyncRedis.from_url(
            self.settings.redis_url, encoding="utf-8", decode_responses=True
        )
        self._publisher = Redis.from_url(
            self.settings.redis_url, encoding="utf-8", decode_responses=True
        )
        try:
            if not bool(await self._subscriber.ping()):
                raise RealtimePublishError("Redis ping failed.")
            self._healthy = True
            self._task = asyncio.create_task(self._listen(), name="realtime-redis-listener")
        except (RedisError, RealtimePublishError):
            self._healthy = False
            logger.exception("realtime_redis_start_failed")

    async def stop(self) -> None:
        self._healthy = False
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        if self._subscriber is not None:
            await self._subscriber.aclose()
        if self._publisher is not None:
            self._publisher.close()
        await self.manager.disconnect_all()

    def is_available(self) -> bool:
        return self.settings.realtime_enabled and self._healthy

    def publish(self, *, organization_id: uuid.UUID, message: RealtimeMessage) -> None:
        if not self.settings.realtime_enabled:
            return
        if self._publisher is None:
            raise RealtimePublishError("Realtime publisher is not available.")
        try:
            self._publisher.publish(
                self._channel(organization_id),
                message.model_dump_json(),
            )
        except RedisError as exc:
            logger.exception("realtime_publish_failed")
            raise RealtimePublishError("Realtime publication failed.") from exc

    def publish_user(
        self, *, organization_id: uuid.UUID, user_id: uuid.UUID, message: RealtimeMessage
    ) -> None:
        if not self.settings.realtime_enabled:
            return
        if self._publisher is None:
            raise RealtimePublishError("Realtime publisher is not available.")
        envelope = {
            "scope": "user",
            "user_id": str(user_id),
            "message": message.model_dump(mode="json"),
        }
        try:
            self._publisher.publish(self._channel(organization_id), json_dumps(envelope))
        except RedisError as exc:
            logger.exception("realtime_publish_failed")
            raise RealtimePublishError("Realtime publication failed.") from exc

    async def _listen(self) -> None:
        if self._subscriber is None:
            return
        pubsub = self._subscriber.pubsub()
        pattern = f"{self.settings.realtime_redis_channel_namespace}:*"
        try:
            await pubsub.psubscribe(pattern)
            async for raw in pubsub.listen():
                if raw.get("type") not in {"message", "pmessage"}:
                    continue
                channel = str(raw.get("channel", ""))
                organization_id = self._organization_id_from_channel(channel)
                if organization_id is None:
                    continue
                try:
                    parsed = parse_realtime_payload(str(raw["data"]))
                except (KeyError, ValidationError, ValueError):
                    logger.warning("realtime_message_validation_failed")
                    continue
                if parsed.user_id is None:
                    await self.manager.broadcast_local(
                        organization_id=organization_id,
                        message=parsed.message,
                    )
                else:
                    await self.manager.send_user_local(
                        organization_id=organization_id,
                        user_id=parsed.user_id,
                        message=parsed.message,
                    )
        except asyncio.CancelledError:
            raise
        except RedisError:
            self._healthy = False
            logger.exception("realtime_redis_listener_failed")
            await self.manager.disconnect_all()
        finally:
            await cast(Any, pubsub).aclose()

    def _channel(self, organization_id: uuid.UUID) -> str:
        return f"{self.settings.realtime_redis_channel_namespace}:{organization_id}"

    def _organization_id_from_channel(self, channel: str) -> uuid.UUID | None:
        prefix = f"{self.settings.realtime_redis_channel_namespace}:"
        if not channel.startswith(prefix):
            return None
        try:
            return uuid.UUID(channel.removeprefix(prefix))
        except ValueError:
            return None


@dataclass(slots=True)
class RedisRealtimePublisher:
    settings: Settings
    _publisher: Redis | None = None

    def _client(self) -> Redis:
        if self._publisher is None:
            self._publisher = Redis.from_url(
                self.settings.redis_url, encoding="utf-8", decode_responses=True
            )
        return self._publisher

    def publish(self, *, organization_id: uuid.UUID, message: RealtimeMessage) -> None:
        if not self.settings.realtime_enabled:
            return
        try:
            self._client().publish(self._channel(organization_id), message.model_dump_json())
        except RedisError as exc:
            logger.exception("realtime_publish_failed")
            raise RealtimePublishError("Realtime publication failed.") from exc

    def publish_user(
        self, *, organization_id: uuid.UUID, user_id: uuid.UUID, message: RealtimeMessage
    ) -> None:
        if not self.settings.realtime_enabled:
            return
        envelope = {
            "scope": "user",
            "user_id": str(user_id),
            "message": message.model_dump(mode="json"),
        }
        try:
            self._client().publish(self._channel(organization_id), json_dumps(envelope))
        except RedisError as exc:
            logger.exception("realtime_publish_failed")
            raise RealtimePublishError("Realtime publication failed.") from exc

    def close(self) -> None:
        if self._publisher is not None:
            self._publisher.close()

    def _channel(self, organization_id: uuid.UUID) -> str:
        return f"{self.settings.realtime_redis_channel_namespace}:{organization_id}"


@dataclass(slots=True)
class InProcessRealtimeBroker:
    manager: RealtimeConnectionManager
    available: bool = True
    published: list[tuple[uuid.UUID, RealtimeMessage]] = field(default_factory=list)
    published_user: list[tuple[uuid.UUID, uuid.UUID, RealtimeMessage]] = field(default_factory=list)

    async def start(self) -> None:
        self.available = True

    async def stop(self) -> None:
        self.available = False
        await self.manager.disconnect_all()

    def is_available(self) -> bool:
        return self.available

    def publish(self, *, organization_id: uuid.UUID, message: RealtimeMessage) -> None:
        if not self.available:
            raise RealtimePublishError("Realtime broker is not available.")
        self.published.append((organization_id, message))
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            asyncio.run(
                self.manager.broadcast_local(organization_id=organization_id, message=message)
            )
            return
        loop.create_task(
            self.manager.broadcast_local(organization_id=organization_id, message=message)
        )

    def publish_user(
        self, *, organization_id: uuid.UUID, user_id: uuid.UUID, message: RealtimeMessage
    ) -> None:
        if not self.available:
            raise RealtimePublishError("Realtime broker is not available.")
        self.published.append((organization_id, message))
        self.published_user.append((organization_id, user_id, message))
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            asyncio.run(
                self.manager.send_user_local(
                    organization_id=organization_id,
                    user_id=user_id,
                    message=message,
                )
            )
            return
        loop.create_task(
            self.manager.send_user_local(
                organization_id=organization_id,
                user_id=user_id,
                message=message,
            )
        )


def build_event_summary(event: Event) -> dict[str, Any]:
    uploaded_media = [
        media
        for media in event.media_items
        if getattr(media.upload_status, "value", None) == "uploaded"
    ]
    return {
        "id": str(event.id),
        "event_type": event.event_type.value,
        "status": event.status.value,
        "severity": event.severity.value,
        "camera_id": str(event.camera_id),
        "camera_name": event.camera.name if event.camera is not None else None,
        "zone_id": str(event.zone_id) if event.zone_id is not None else None,
        "confidence": event.confidence,
        "person_count": event.person_count,
        "detected_at": utc_iso(event.edge_detected_at or event.occurred_at),
        "created_at": utc_iso(event.created_at),
        "media": {
            "total": len(event.media_items),
            "uploaded": len(uploaded_media),
            "has_snapshot": any(media.media_type.value == "snapshot" for media in uploaded_media),
            "has_clip": any(media.media_type.value == "clip" for media in uploaded_media),
        },
    }


def build_media_summary(media: EventMedia) -> dict[str, Any]:
    return {
        "event_id": str(media.event_id),
        "media_id": str(media.id),
        "media_type": media.media_type.value,
        "upload_status": media.upload_status.value,
        "content_type": media.content_type or media.mime_type,
        "expected_size_bytes": media.expected_size_bytes,
        "actual_size_bytes": media.actual_size_bytes,
        "uploaded_at": utc_iso(media.uploaded_at),
    }


def build_notification_summary(notification: Notification) -> dict[str, Any]:
    event = notification.event
    return {
        "id": str(notification.id),
        "event_id": str(notification.event_id),
        "alert_rule_id": str(notification.alert_rule_id),
        "title": notification.title,
        "body": notification.body,
        "event_type": event.event_type.value,
        "severity": notification.severity.value,
        "created_at": utc_iso(notification.created_at),
        "read": notification.read_at is not None,
        "read_at": utc_iso(notification.read_at),
    }


def build_metric_summary(bucket: MetricBucket) -> dict[str, Any]:
    return {
        "camera_id": str(bucket.camera_id),
        "zone_id": str(bucket.zone_id) if bucket.zone_id is not None else None,
        "metric_type": bucket.metric_type.value,
        "bucket_start": utc_iso(bucket.bucket_start),
        "bucket_seconds": bucket.bucket_seconds,
        "value": bucket.value,
        "minimum_value": bucket.minimum_value,
        "maximum_value": bucket.maximum_value,
        "last_value": bucket.last_value,
        "sample_count": bucket.sample_count,
        "received_at": utc_iso(bucket.received_at),
    }


def realtime_message(message_type: str, payload: dict[str, Any]) -> RealtimeMessage:
    return RealtimeMessage(
        type=cast(RealtimeMessageType, message_type),
        occurred_at=utc_now(),
        payload=payload,
    )


def publish_event_created(publisher: RealtimePublisher | None, event: Event) -> None:
    if publisher is None:
        return
    _publish_safely(
        publisher,
        organization_id=event.organization_id,
        message=realtime_message("event.created", build_event_summary(event)),
    )


def publish_event_updated(
    publisher: RealtimePublisher | None,
    *,
    event: Event,
    previous_status: str,
    action: str,
    actor_user_id: uuid.UUID,
    action_timestamp: datetime,
) -> None:
    if publisher is None:
        return
    _publish_safely(
        publisher,
        organization_id=event.organization_id,
        message=realtime_message(
            "event.updated",
            {
                "event_id": str(event.id),
                "previous_status": previous_status,
                "new_status": event.status.value,
                "action": action,
                "actor_user_id": str(actor_user_id),
                "action_timestamp": utc_iso(action_timestamp),
                "event": build_event_summary(event),
            },
        ),
    )


def publish_media_updated(
    publisher: RealtimePublisher | None,
    *,
    organization_id: uuid.UUID,
    media: EventMedia,
) -> None:
    if publisher is None:
        return
    _publish_safely(
        publisher,
        organization_id=organization_id,
        message=realtime_message("event.media_updated", build_media_summary(media)),
    )


def publish_notification_created(
    publisher: RealtimePublisher | None,
    *,
    notification: Notification,
) -> None:
    if publisher is None:
        return
    _publish_user_safely(
        publisher,
        organization_id=notification.organization_id,
        user_id=notification.recipient_user_id,
        message=realtime_message("notification.created", build_notification_summary(notification)),
    )


def publish_notification_updated(
    publisher: RealtimePublisher | None,
    *,
    notification: Notification,
) -> None:
    if publisher is None:
        return
    _publish_user_safely(
        publisher,
        organization_id=notification.organization_id,
        user_id=notification.recipient_user_id,
        message=realtime_message("notification.updated", build_notification_summary(notification)),
    )


def publish_metric_updated(publisher: RealtimePublisher | None, bucket: MetricBucket) -> None:
    if publisher is None:
        return
    _publish_safely(
        publisher,
        organization_id=bucket.organization_id,
        message=realtime_message("metric.updated", build_metric_summary(bucket)),
    )


def _publish_safely(
    publisher: RealtimePublisher,
    *,
    organization_id: uuid.UUID,
    message: RealtimeMessage,
) -> None:
    try:
        publisher.publish(organization_id=organization_id, message=message)
    except RealtimePublishError:
        logger.exception("realtime_publish_failed")


def _publish_user_safely(
    publisher: RealtimePublisher,
    *,
    organization_id: uuid.UUID,
    user_id: uuid.UUID,
    message: RealtimeMessage,
) -> None:
    try:
        publisher.publish_user(organization_id=organization_id, user_id=user_id, message=message)
    except RealtimePublishError:
        logger.exception("realtime_publish_failed")


def websocket_authenticator(
    *,
    session_factory: Callable[[], Session],
    settings: Settings,
) -> Callable[[str | None], Awaitable[User | None]]:
    async def authenticate(access_token: str | None) -> User | None:
        if access_token is None:
            return None
        session = session_factory()
        try:
            authenticated = AuthService(session=session, settings=settings).get_authenticated_user(
                access_token
            )
            return authenticated.user
        except Exception:
            return None
        finally:
            session.close()

    return authenticate
