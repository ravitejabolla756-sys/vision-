from __future__ import annotations

import asyncio
import json
import uuid
from collections.abc import Generator
from typing import Any, cast

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session
from starlette.websockets import WebSocketDisconnect

from app.api.dependencies.events import get_object_storage
from app.core.config import get_settings, reset_settings_cache
from app.db.enums import UserRole, UserStatus
from app.db.models import User
from app.db.session import get_session_factory
from app.main_state import set_realtime_components
from app.services.realtime import (
    InProcessRealtimeBroker,
    RealtimeConnection,
    RealtimeConnectionManager,
    realtime_message,
)
from tests.helpers import add_staff_user, csrf_headers, login, register_owner
from tests.test_cameras import _create_camera
from tests.test_edge_pairing import create_pairing_code, edge_headers, pair_device
from tests.test_events import FakeObjectStorage, _event_payload


@pytest.fixture
def realtime_broker(
    monkeypatch: pytest.MonkeyPatch,
) -> Generator[InProcessRealtimeBroker, None, None]:
    monkeypatch.setenv("VISIONGUARD_ENV", "test")
    monkeypatch.setenv("BACKEND_WEBSOCKET_ORIGINS", "http://localhost:3000")
    monkeypatch.setenv("BACKEND_REALTIME_AUTH_REVALIDATION_INTERVAL_SECONDS", "5")
    monkeypatch.setenv("BACKEND_REALTIME_HEARTBEAT_INTERVAL_SECONDS", "5")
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


def _headers(origin: str = "http://localhost:3000") -> dict[str, str]:
    return {"origin": origin}


def _pair_camera(client: TestClient) -> tuple[str, uuid.UUID]:
    _code_id, raw_code = create_pairing_code(client)
    device_id, credential = pair_device(client, raw_code)
    camera_id = _create_camera(client, device_id)
    return credential, camera_id


def _create_event(client: TestClient, credential: str, camera_id: uuid.UUID) -> uuid.UUID:
    response = client.post(
        "/api/v1/edge/events",
        headers=edge_headers(credential),
        json=_event_payload(camera_id),
    )
    assert response.status_code == 200, response.text
    return uuid.UUID(response.json()["data"]["event"]["id"])


def test_authenticated_websocket_connection_sends_ready(
    client: TestClient, app_schema: None, realtime_broker: InProcessRealtimeBroker
) -> None:
    user_id, organization_id = register_owner(client, email="owner@ws.example.com")

    with client.websocket_connect("/api/v1/ws/events", headers=_headers()) as websocket:
        ready = websocket.receive_json()

    assert ready["type"] == "connection.ready"
    assert ready["version"] == 1
    assert ready["payload"]["user_id"] == str(user_id)
    assert ready["payload"]["organization_id"] == str(organization_id)
    assert ready["payload"]["resync_required"] is True
    assert ready["payload"]["resync_endpoint"] == "/api/v1/events"


def test_websocket_rejects_unauthenticated_invalid_origin_and_query_string(
    client: TestClient, app_schema: None, realtime_broker: InProcessRealtimeBroker
) -> None:
    with pytest.raises(WebSocketDisconnect):
        client.websocket_connect("/api/v1/ws/events", headers=_headers()).__enter__()

    register_owner(client, email="owner@ws-origin.example.com")
    with pytest.raises(WebSocketDisconnect):
        client.websocket_connect(
            "/api/v1/ws/events",
            headers=_headers("https://evil.example.com"),
        ).__enter__()
    with pytest.raises(WebSocketDisconnect):
        client.websocket_connect(
            "/api/v1/ws/events?access_token=unsafe",
            headers=_headers(),
        ).__enter__()


def test_all_staff_roles_can_connect_and_inactive_staff_cannot(
    client: TestClient, app_schema: None, realtime_broker: InProcessRealtimeBroker
) -> None:
    _owner_id, organization_id = register_owner(
        client,
        email="owner@ws-roles.example.com",
        slug="ws-roles",
    )
    for role in (UserRole.OWNER, UserRole.ADMIN, UserRole.OPERATOR, UserRole.VIEWER):
        email = (
            "owner@ws-roles.example.com"
            if role is UserRole.OWNER
            else f"{role.value}@ws-roles.example.com"
        )
        if role is not UserRole.OWNER:
            add_staff_user(organization_id, email=email, role=role)
        login(client, email=email, organization_slug="ws-roles")
        with client.websocket_connect("/api/v1/ws/events", headers=_headers()) as websocket:
            assert websocket.receive_json()["type"] == "connection.ready"

    disabled_email = "disabled@ws-roles.example.com"
    add_staff_user(
        organization_id,
        email=disabled_email,
        role=UserRole.VIEWER,
        status=UserStatus.DISABLED,
    )
    login_response = client.post(
        "/api/v1/auth/login",
        json={
            "email": disabled_email,
            "organization_slug": "ws-roles",
            "password": "Password1",
        },
    )
    assert login_response.status_code == 403


def test_revoked_session_cannot_connect(
    client: TestClient, app_schema: None, realtime_broker: InProcessRealtimeBroker
) -> None:
    user_id, _organization_id = register_owner(client, email="owner@ws-revoked.example.com")
    session: Session = get_session_factory()()
    try:
        user = session.get(User, user_id)
        assert user is not None
        user.session_version += 1
        session.commit()
    finally:
        session.close()

    with pytest.raises(WebSocketDisconnect):
        client.websocket_connect("/api/v1/ws/events", headers=_headers()).__enter__()


def test_existing_connection_closes_after_session_revocation(
    client: TestClient,
    app_schema: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("VISIONGUARD_ENV", "test")
    monkeypatch.setenv("BACKEND_WEBSOCKET_ORIGINS", "http://localhost:3000")
    monkeypatch.setenv("BACKEND_REALTIME_AUTH_REVALIDATION_INTERVAL_SECONDS", "1")
    reset_settings_cache()
    manager = RealtimeConnectionManager(max_connections_per_user=5, queue_size=5)
    broker = InProcessRealtimeBroker(manager=manager)
    set_realtime_components(broker=broker, manager=manager)
    try:
        user_id, _organization_id = register_owner(
            client, email="owner@ws-live-revoked.example.com"
        )
        with client.websocket_connect("/api/v1/ws/events", headers=_headers()) as websocket:
            assert websocket.receive_json()["type"] == "connection.ready"
            session: Session = get_session_factory()()
            try:
                user = session.get(User, user_id)
                assert user is not None
                user.session_version += 1
                session.commit()
            finally:
                session.close()
            with pytest.raises(WebSocketDisconnect):
                websocket.receive_json()
    finally:
        set_realtime_components(broker=None, manager=None)
        asyncio.run(manager.disconnect_all())
        reset_settings_cache()


def test_edge_event_created_is_published_once_and_duplicate_retry_is_silent(
    client: TestClient, app_schema: None, realtime_broker: InProcessRealtimeBroker
) -> None:
    register_owner(client, email="owner@ws-created.example.com")
    credential, camera_id = _pair_camera(client)

    first = client.post(
        "/api/v1/edge/events",
        headers=edge_headers(credential),
        json=_event_payload(camera_id),
    )
    duplicate = client.post(
        "/api/v1/edge/events",
        headers=edge_headers(credential),
        json=_event_payload(camera_id),
    )
    messages = [message for _org, message in realtime_broker.published]

    assert first.status_code == 200
    assert duplicate.json()["data"]["ingestion_status"] == "duplicate"
    assert [message.type for message in messages] == ["event.created"]
    payload_text = json.dumps(messages[0].payload).lower()
    assert "upload_url" not in payload_text
    assert "access_url" not in payload_text
    assert "storage_key" not in payload_text
    assert "credential" not in payload_text


def test_lifecycle_and_media_updates_publish_safe_messages(
    client: TestClient, app_schema: None, realtime_broker: InProcessRealtimeBroker
) -> None:
    storage = FakeObjectStorage()
    app = cast(Any, client.app)
    app.dependency_overrides[get_object_storage] = lambda: storage
    try:
        register_owner(client, email="owner@ws-updated.example.com")
        credential, camera_id = _pair_camera(client)
        event_id = _create_event(client, credential, camera_id)

        acknowledged = client.post(
            f"/api/v1/events/{event_id}/acknowledge",
            headers=csrf_headers(client),
            json={"note": "Reviewing"},
        )
        resolved = client.post(
            f"/api/v1/events/{event_id}/resolve",
            headers=csrf_headers(client),
            json={"reason_code": "handled"},
        )
        terminal_reject = client.post(
            f"/api/v1/events/{event_id}/false-positive",
            headers=csrf_headers(client),
            json={"reason_code": "late"},
        )

        other_event_id = _create_event(client, credential, camera_id)
        upload = client.post(
            f"/api/v1/edge/events/{other_event_id}/media/uploads",
            headers=edge_headers(credential),
            json={
                "media_type": "snapshot",
                "content_type": "image/jpeg",
                "expected_size_bytes": 1234,
            },
        )
        media_id = upload.json()["data"]["id"]
        completed = client.post(
            f"/api/v1/edge/events/{other_event_id}/media/{media_id}/complete",
            headers=edge_headers(credential),
            json={},
        )

        assert acknowledged.status_code == 200
        assert resolved.status_code == 200
        assert terminal_reject.status_code == 409
        assert completed.status_code == 200

        message_types = [message.type for _org, message in realtime_broker.published]
        assert message_types.count("event.updated") == 2
        assert message_types.count("event.media_updated") == 1
        assert all(
            forbidden not in json.dumps(message.payload).lower()
            for _org, message in realtime_broker.published
            for forbidden in ("upload_url", "access_url", "storage_key", "rtsp://")
        )
    finally:
        app.dependency_overrides.pop(get_object_storage, None)


def test_false_positive_update_cross_tenant_isolation_and_rest_without_clients(
    client: TestClient, app_schema: None, realtime_broker: InProcessRealtimeBroker
) -> None:
    _owner_id, organization_id = register_owner(
        client,
        email="owner@ws-tenant-a.example.com",
        slug="ws-tenant-a",
    )
    credential, camera_id = _pair_camera(client)
    event_id = _create_event(client, credential, camera_id)
    marked = client.post(
        f"/api/v1/events/{event_id}/false-positive",
        headers=csrf_headers(client),
        json={"reason_code": "simulation"},
    )

    other = TestClient(client.app)
    register_owner(other, email="owner@ws-tenant-b.example.com", slug="ws-tenant-b")
    cross_tenant = other.get(f"/api/v1/events/{event_id}")

    assert marked.status_code == 200
    assert cross_tenant.status_code == 404
    assert realtime_broker.published[-1][0] == organization_id
    assert realtime_broker.published[-1][1].type == "event.updated"


def test_per_user_connection_limit(
    client: TestClient, app_schema: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("VISIONGUARD_ENV", "test")
    monkeypatch.setenv("BACKEND_WEBSOCKET_ORIGINS", "http://localhost:3000")
    reset_settings_cache()
    manager = RealtimeConnectionManager(max_connections_per_user=1, queue_size=2)
    broker = InProcessRealtimeBroker(manager=manager)
    set_realtime_components(broker=broker, manager=manager)
    try:
        register_owner(client, email="owner@ws-limit.example.com")
        with client.websocket_connect("/api/v1/ws/events", headers=_headers()):
            with pytest.raises(WebSocketDisconnect):
                client.websocket_connect("/api/v1/ws/events", headers=_headers()).__enter__()
    finally:
        set_realtime_components(broker=None, manager=None)
        asyncio.run(manager.disconnect_all())
        reset_settings_cache()


def test_realtime_broker_unavailable_rejects_socket_but_rest_event_api_works(
    client: TestClient, app_schema: None, realtime_broker: InProcessRealtimeBroker
) -> None:
    realtime_broker.available = False
    register_owner(client, email="owner@ws-down.example.com")
    credential, camera_id = _pair_camera(client)

    with pytest.raises(WebSocketDisconnect):
        client.websocket_connect("/api/v1/ws/events", headers=_headers()).__enter__()

    response = client.post(
        "/api/v1/edge/events",
        headers=edge_headers(credential),
        json=_event_payload(camera_id),
    )
    assert response.status_code == 200


def test_connection_manager_backpressure_removes_slow_connection() -> None:
    class FakeWebSocket:
        def __init__(self) -> None:
            self.close_code: int | None = None

        async def close(self, code: int) -> None:
            self.close_code = code

    async def scenario() -> None:
        manager = RealtimeConnectionManager(max_connections_per_user=5, queue_size=1)
        websocket = FakeWebSocket()
        organization_id = uuid.uuid4()
        user_id = uuid.uuid4()
        connection = RealtimeConnection(
            websocket=cast(Any, websocket),
            organization_id=organization_id,
            user_id=user_id,
            queue=asyncio.Queue(maxsize=1),
        )
        manager._connections[organization_id][user_id].add(connection)  # noqa: SLF001
        first = realtime_message("system.heartbeat", {})
        second = realtime_message("system.heartbeat", {})
        await manager.broadcast_local(organization_id=organization_id, message=first)
        await manager.broadcast_local(organization_id=organization_id, message=second)
        assert websocket.close_code == 1013
        assert await manager.connection_count(organization_id=organization_id, user_id=user_id) == 0

    asyncio.run(scenario())
