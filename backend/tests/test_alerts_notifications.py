from __future__ import annotations

import asyncio
import base64
import hashlib
import hmac
import json
import uuid
from collections.abc import Generator
from datetime import UTC, datetime
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings, reset_settings_cache
from app.db.enums import (
    NotificationChannel,
    NotificationDeliveryStatus,
    NotificationEvaluationStatus,
    UserRole,
    UserStatus,
)
from app.db.models import (
    Notification,
    NotificationDelivery,
    NotificationEvaluation,
    NotificationSuppression,
    ProviderWebhookEvent,
)
from app.db.session import get_session_factory
from app.main_state import set_realtime_components
from app.services.email import build_event_email
from app.services.notifications import NotificationService
from app.services.realtime import InProcessRealtimeBroker, RealtimeConnectionManager
from tests.helpers import add_staff_user, csrf_headers, login, register_owner
from tests.test_cameras import _create_camera
from tests.test_edge_pairing import create_pairing_code, edge_headers, pair_device
from tests.test_events import _event_payload


@pytest.fixture
def realtime_broker(monkeypatch: pytest.MonkeyPatch) -> Generator[InProcessRealtimeBroker]:
    monkeypatch.setenv("VISIONGUARD_ENV", "test")
    monkeypatch.setenv("BACKEND_WEBSOCKET_ORIGINS", "http://localhost:3000")
    reset_settings_cache()
    settings = get_settings()
    manager = RealtimeConnectionManager(
        max_connections_per_user=settings.realtime_max_connections_per_user,
        queue_size=settings.realtime_connection_queue_size,
    )
    broker = InProcessRealtimeBroker(manager=manager)
    set_realtime_components(broker=broker, manager=manager)
    try:
        yield broker
    finally:
        set_realtime_components(broker=None, manager=None)
        asyncio.run(manager.disconnect_all())
        reset_settings_cache()


def _pair_camera_and_zone(client: TestClient) -> tuple[str, uuid.UUID, uuid.UUID]:
    _code_id, raw_code = create_pairing_code(client)
    device_id, credential = pair_device(client, raw_code)
    camera_id = _create_camera(client, device_id, name=f"camera-{uuid.uuid4().hex[:6]}")
    zone_id = _create_zone(client, camera_id)
    return credential, camera_id, zone_id


def _create_zone(client: TestClient, camera_id: uuid.UUID) -> uuid.UUID:
    response = client.post(
        f"/api/v1/cameras/{camera_id}/zones",
        headers=csrf_headers(client),
        json={
            "name": f"Restricted {uuid.uuid4().hex[:6]}",
            "zone_type": "restricted",
            "normalized_polygon": [
                {"x": 0.1, "y": 0.1},
                {"x": 0.8, "y": 0.1},
                {"x": 0.8, "y": 0.8},
            ],
        },
    )
    assert response.status_code == 201, response.text
    return uuid.UUID(response.json()["data"]["id"])


def _create_rule(
    client: TestClient,
    *,
    recipient_id: uuid.UUID,
    camera_ids: list[uuid.UUID] | None = None,
    zone_ids: list[uuid.UUID] | None = None,
    channels: list[str] | None = None,
    event_type: str = "intrusion",
    cooldown_seconds: int = 60,
    minimum_confidence: float | None = 0.7,
    minimum_severity: str | None = None,
) -> uuid.UUID:
    payload: dict[str, Any] = {
        "name": f"Rule {uuid.uuid4().hex[:6]}",
        "event_type": event_type,
        "minimum_confidence": minimum_confidence,
        "cooldown_seconds": cooldown_seconds,
        "camera_ids": [str(value) for value in camera_ids or []],
        "zone_ids": [str(value) for value in zone_ids or []],
        "recipient_user_ids": [str(recipient_id)],
        "channels": channels or ["in_app", "email"],
    }
    if minimum_severity is not None:
        payload["minimum_severity"] = minimum_severity
    response = client.post("/api/v1/alert-rules", headers=csrf_headers(client), json=payload)
    assert response.status_code == 201, response.text
    return uuid.UUID(response.json()["data"]["id"])


def _ingest_event(
    client: TestClient,
    *,
    credential: str,
    camera_id: uuid.UUID,
    zone_id: uuid.UUID | None = None,
    edge_event_id: str = "evt-alert-1",
    confidence: float = 0.91,
) -> uuid.UUID:
    payload = _event_payload(camera_id, edge_event_id=edge_event_id)
    payload["confidence"] = confidence
    if zone_id is not None:
        payload["zone_id"] = str(zone_id)
    response = client.post("/api/v1/edge/events", headers=edge_headers(credential), json=payload)
    assert response.status_code == 200, response.text
    return uuid.UUID(response.json()["data"]["event"]["id"])


def _run_worker_once(realtime_publisher: Any | None = None) -> None:
    session = get_session_factory()()
    try:
        service = NotificationService(
            session=session,
            settings=get_settings(),
            realtime_publisher=realtime_publisher,
            worker_id="test-worker",
        )
        service.process_due_evaluations(limit=20)
        service.process_due_deliveries(limit=20)
    finally:
        session.close()


def test_alert_rule_rbac_validation_and_tenant_isolation(
    client: TestClient, app_schema: None
) -> None:
    _owner_id, organization_id = register_owner(
        client,
        email="owner@alerts.example.com",
        slug="alerts",
    )
    recipient_id = add_staff_user(
        organization_id,
        email="operator@alerts.example.com",
        role=UserRole.OPERATOR,
    )
    credential, camera_id, zone_id = _pair_camera_and_zone(client)
    rule_id = _create_rule(
        client,
        recipient_id=recipient_id,
        camera_ids=[camera_id],
        zone_ids=[zone_id],
    )

    listed = client.get("/api/v1/alert-rules")
    fetched = client.get(f"/api/v1/alert-rules/{rule_id}")
    patched = client.patch(
        f"/api/v1/alert-rules/{rule_id}",
        headers=csrf_headers(client),
        json={"cooldown_seconds": 5},
    )

    login(client, email="operator@alerts.example.com", organization_slug="alerts")
    operator_read = client.get(f"/api/v1/alert-rules/{rule_id}")
    operator_mutate = client.patch(
        f"/api/v1/alert-rules/{rule_id}",
        headers=csrf_headers(client),
        json={"cooldown_seconds": 10},
    )

    other = TestClient(client.app)
    register_owner(other, email="owner@alerts-other.example.com", slug="alerts-other")
    cross_tenant = other.get(f"/api/v1/alert-rules/{rule_id}")

    disabled_id = add_staff_user(
        organization_id,
        email="disabled@alerts.example.com",
        role=UserRole.VIEWER,
        status=UserStatus.DISABLED,
    )
    login(client, email="owner@alerts.example.com", organization_slug="alerts")
    disabled_recipient = client.post(
        "/api/v1/alert-rules",
        headers=csrf_headers(client),
        json={
            "name": "Bad recipient",
            "event_type": "intrusion",
            "recipient_user_ids": [str(disabled_id)],
            "channels": ["in_app"],
        },
    )
    unsupported = client.post(
        "/api/v1/alert-rules",
        headers=csrf_headers(client),
        json={
            "name": "Unsupported",
            "event_type": "invalid_event_type",
            "recipient_user_ids": [str(recipient_id)],
            "channels": ["in_app"],
        },
    )
    invalid_confidence = client.post(
        "/api/v1/alert-rules",
        headers=csrf_headers(client),
        json={
            "name": "Bad confidence",
            "event_type": "intrusion",
            "minimum_confidence": 2,
            "recipient_user_ids": [str(recipient_id)],
            "channels": ["in_app"],
        },
    )

    assert credential
    assert listed.status_code == 200
    assert fetched.status_code == 200
    assert patched.status_code == 200
    assert operator_read.status_code == 200
    assert operator_mutate.status_code == 403
    assert cross_tenant.status_code == 404
    assert disabled_recipient.status_code == 422
    assert unsupported.status_code == 422
    assert invalid_confidence.status_code == 422


def test_event_creates_one_evaluation_and_matching_notification_flow(
    client: TestClient, app_schema: None
) -> None:
    _owner_id, organization_id = register_owner(
        client,
        email="owner@notify.example.com",
        slug="notify",
    )
    recipient_id = add_staff_user(
        organization_id,
        email="recipient@notify.example.com",
        role=UserRole.OPERATOR,
    )
    credential, camera_id, zone_id = _pair_camera_and_zone(client)
    rule_id = _create_rule(
        client,
        recipient_id=recipient_id,
        camera_ids=[camera_id],
        zone_ids=[zone_id],
    )

    event_id = _ingest_event(
        client,
        credential=credential,
        camera_id=camera_id,
        zone_id=zone_id,
    )
    duplicate = client.post(
        "/api/v1/edge/events",
        headers=edge_headers(credential),
        json={**_event_payload(camera_id, edge_event_id="evt-alert-1"), "zone_id": str(zone_id)},
    )
    _run_worker_once()

    session: Session = get_session_factory()()
    try:
        evaluations = list(
            session.scalars(
                select(NotificationEvaluation).where(NotificationEvaluation.event_id == event_id)
            )
        )
        notifications = list(
            session.scalars(
                select(Notification).where(
                    Notification.event_id == event_id,
                    Notification.alert_rule_id == rule_id,
                )
            )
        )
        deliveries = list(
            session.scalars(
                select(NotificationDelivery).where(
                    NotificationDelivery.notification_id == notifications[0].id
                )
            )
        )
        assert len(evaluations) == 1
        assert evaluations[0].status == NotificationEvaluationStatus.COMPLETED
        assert len(notifications) == 1
        assert notifications[0].recipient_user_id == recipient_id
        assert {delivery.channel for delivery in deliveries} == {
            NotificationChannel.IN_APP,
            NotificationChannel.EMAIL,
        }
        assert all(
            delivery.status == NotificationDeliveryStatus.DELIVERED for delivery in deliveries
        )
    finally:
        session.close()

    login(client, email="recipient@notify.example.com", organization_slug="notify")
    listed = client.get("/api/v1/notifications")
    count = client.get("/api/v1/notifications/unread-count")
    notification_id = listed.json()["data"][0]["id"]
    read = client.post(
        f"/api/v1/notifications/{notification_id}/read", headers=csrf_headers(client)
    )

    other_user_id = add_staff_user(
        organization_id,
        email="other@notify.example.com",
        role=UserRole.VIEWER,
    )
    assert other_user_id
    login(client, email="other@notify.example.com", organization_slug="notify")
    cross_user = client.get(f"/api/v1/notifications/{notification_id}")

    assert duplicate.json()["data"]["ingestion_status"] == "duplicate"
    assert listed.status_code == 200
    assert count.json()["data"]["unread_count"] == 1
    assert read.status_code == 200
    assert read.json()["data"]["status"] == "read"
    assert cross_user.status_code == 404


def test_non_matching_disabled_and_cooldown_behaviour(client: TestClient, app_schema: None) -> None:
    _owner_id, organization_id = register_owner(
        client,
        email="owner@cooldown.example.com",
        slug="cooldown",
    )
    recipient_id = add_staff_user(
        organization_id,
        email="recipient@cooldown.example.com",
        role=UserRole.OPERATOR,
    )
    credential, camera_id, zone_id = _pair_camera_and_zone(client)
    _create_rule(
        client,
        recipient_id=recipient_id,
        camera_ids=[camera_id],
        zone_ids=[zone_id],
        cooldown_seconds=300,
        channels=["in_app"],
    )
    _create_rule(
        client,
        recipient_id=recipient_id,
        channels=["in_app"],
        minimum_confidence=0.99,
    )
    disabled_rule = _create_rule(client, recipient_id=recipient_id, channels=["in_app"])
    client.post(f"/api/v1/alert-rules/{disabled_rule}/deactivate", headers=csrf_headers(client))

    first_event_id = _ingest_event(
        client,
        credential=credential,
        camera_id=camera_id,
        zone_id=zone_id,
        edge_event_id="evt-cooldown-1",
    )
    second_event_id = _ingest_event(
        client,
        credential=credential,
        camera_id=camera_id,
        zone_id=zone_id,
        edge_event_id="evt-cooldown-2",
    )
    _run_worker_once()
    _run_worker_once()

    session: Session = get_session_factory()()
    try:
        notification_count = session.scalar(select(func.count(Notification.id)))
        suppression_count = session.scalar(select(func.count(NotificationSuppression.id)))
        event_ids = set(session.scalars(select(NotificationEvaluation.event_id)))
        assert notification_count == 1
        assert suppression_count == 1
        assert {first_event_id, second_event_id} <= event_ids
    finally:
        session.close()


def test_notification_websocket_is_recipient_scoped(
    client: TestClient,
    app_schema: None,
    realtime_broker: Any,
) -> None:
    _owner_id, organization_id = register_owner(
        client,
        email="owner@notify-ws.example.com",
        slug="notify-ws",
    )
    recipient_id = add_staff_user(
        organization_id,
        email="recipient@notify-ws.example.com",
        role=UserRole.OPERATOR,
    )
    other_id = add_staff_user(
        organization_id,
        email="other@notify-ws.example.com",
        role=UserRole.VIEWER,
    )
    credential, camera_id, _zone_id = _pair_camera_and_zone(client)
    _create_rule(client, recipient_id=recipient_id, camera_ids=[camera_id], channels=["in_app"])

    _ingest_event(
        client,
        credential=credential,
        camera_id=camera_id,
        edge_event_id="evt-notify-ws",
    )
    _run_worker_once(realtime_publisher=realtime_broker)
    messages = [
        (user_id, realtime_message)
        for _organization_id, user_id, realtime_message in realtime_broker.published_user
        if realtime_message.type == "notification.created"
    ]

    assert recipient_id != other_id
    assert [user_id for user_id, _message in messages] == [recipient_id]
    message = messages[0][1].model_dump(mode="json")
    assert [
        user_id
        for user_id, realtime_message in messages
        if realtime_message.type == "notification.created"
    ] == [recipient_id]
    assert message["payload"]["event_type"] == "intrusion"
    assert "@" not in json.dumps(message["payload"])


def test_email_template_and_resend_webhook_are_safe_and_idempotent(
    client: TestClient,
    app_schema: None,
    monkeypatch: Any,
) -> None:
    monkeypatch.setenv("RESEND_WEBHOOK_SECRET", "test-secret")
    reset_settings_cache()
    _owner_id, organization_id = register_owner(
        client,
        email="owner@webhook.example.com",
        slug="webhook",
    )
    recipient_id = add_staff_user(
        organization_id,
        email="recipient@webhook.example.com",
        role=UserRole.OPERATOR,
    )
    credential, camera_id, _zone_id = _pair_camera_and_zone(client)
    _create_rule(client, recipient_id=recipient_id, camera_ids=[camera_id])
    _ingest_event(client, credential=credential, camera_id=camera_id)
    _run_worker_once()

    session: Session = get_session_factory()()
    try:
        delivery = session.scalar(
            select(NotificationDelivery).where(
                NotificationDelivery.channel == NotificationChannel.EMAIL
            )
        )
        assert delivery is not None
        notification = delivery.notification
        message = build_event_email(
            settings=get_settings(),
            notification=notification,
            recipient_email="recipient@webhook.example.com",
        )
        assert "upload_url" not in message.text_body.lower()
        assert "rtsp://" not in message.html_body.lower()
        assert "<script>" not in message.html_body.lower()
        provider_message_id = delivery.provider_message_id
    finally:
        session.close()

    invalid = client.post("/api/v1/webhooks/resend", json={"id": "evt-invalid"})
    body = json.dumps(
        {
            "id": "webhook-1",
            "type": "email.delivered",
            "data": {"email_id": provider_message_id},
        },
        separators=(",", ":"),
    ).encode()
    headers = _signed_resend_headers(secret="test-secret", body=body)
    valid = client.post(
        "/api/v1/webhooks/resend",
        content=body,
        headers={**headers, "content-type": "application/json"},
    )
    duplicate = client.post(
        "/api/v1/webhooks/resend",
        content=body,
        headers={**headers, "content-type": "application/json"},
    )

    session = get_session_factory()()
    try:
        events = list(session.scalars(select(ProviderWebhookEvent)))
        updated_delivery = session.get(NotificationDelivery, delivery.id)
        assert updated_delivery is not None
        assert updated_delivery.status == NotificationDeliveryStatus.DELIVERED
        assert len(events) == 1
    finally:
        session.close()

    assert invalid.status_code == 401
    assert valid.status_code == 202
    assert duplicate.status_code == 202


def _signed_resend_headers(*, secret: str, body: bytes) -> dict[str, str]:
    webhook_id = "msg_test"
    timestamp = str(int(datetime.now(UTC).timestamp()))
    signed = b".".join([webhook_id.encode(), timestamp.encode(), body])
    digest = hmac.new(secret.encode(), signed, hashlib.sha256).digest()
    return {
        "svix-id": webhook_id,
        "svix-timestamp": timestamp,
        "svix-signature": f"v1,{base64.b64encode(digest).decode()}",
    }


def test_gemini_enrichment_flow(client: TestClient, app_schema: None, monkeypatch: Any) -> None:
    from app.db.enums import MediaType, MediaUploadStatus
    from app.db.models import Event, EventMedia, Notification

    _owner_id, organization_id = register_owner(
        client,
        email="owner@gemini.example.com",
        slug="gemini",
    )
    recipient_id = add_staff_user(
        organization_id,
        email="recipient@gemini.example.com",
        role=UserRole.OPERATOR,
    )
    credential, camera_id, zone_id = _pair_camera_and_zone(client)
    _ = _create_rule(
        client,
        recipient_id=recipient_id,
        camera_ids=[camera_id],
        zone_ids=[zone_id],
    )

    event_id = _ingest_event(
        client,
        credential=credential,
        camera_id=camera_id,
        zone_id=zone_id,
    )

    session: Session = get_session_factory()()
    try:
        media = EventMedia(
            organization_id=organization_id,
            event_id=event_id,
            media_type=MediaType.SNAPSHOT,
            storage_key="test-snapshot-key",
            mime_type="image/jpeg",
            size_bytes=100,
            upload_status=MediaUploadStatus.UPLOADED,
        )
        session.add(media)
        session.commit()
    finally:
        session.close()

    class MockResponse:
        def __init__(self, data: bytes):
            self.data = data

        def read(self):
            return self.data

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc_val, exc_tb):
            pass

    def mock_urlopen(req, *args, **kwargs):
        if isinstance(req, str) or (
            hasattr(req, "full_url") and "generativelanguage" not in req.full_url
        ):
            return MockResponse(b"fake_image_bytes")
        else:
            res_json = {
                "candidates": [
                    {"content": {"parts": [{"text": "A person is walking down the street."}]}}
                ]
            }
            return MockResponse(json.dumps(res_json).encode())

    import urllib.request

    monkeypatch.setattr(urllib.request, "urlopen", mock_urlopen)

    from app.core.config import get_settings

    settings = get_settings()
    monkeypatch.setattr(settings, "gemini_api_key", "mock-gemini-key")

    _run_worker_once()

    session = get_session_factory()()
    try:
        event = session.get(Event, event_id)
        assert event is not None
        assert event.event_metadata is not None
        assert event.event_metadata.get("ai_description") == "A person is walking down the street."

        notifications = list(
            session.scalars(
                select(Notification).where(
                    Notification.event_id == event_id,
                )
            )
        )
        assert len(notifications) == 1
        assert "A person is walking down the street" in notifications[0].body
    finally:
        session.close()
