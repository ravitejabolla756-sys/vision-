from __future__ import annotations

import json

import httpx
import pytest
from pydantic import SecretStr

from visionguard_edge.client import (
    EdgeApiClient,
    EdgeAuthenticationError,
    EdgeRequestError,
)
from visionguard_edge.identity import DeviceIdentity


def identity() -> DeviceIdentity:
    return DeviceIdentity(
        device_id="11111111-1111-1111-1111-111111111111",
        credential=SecretStr("11111111-1111-1111-1111-111111111111.permanent-secret"),
        heartbeat_interval_seconds=30,
    )


def test_pairing_client_sends_metadata_and_parses_credential() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        assert request.url.path == "/api/v1/edge/pair"
        assert body["pairing_code"] == "pairing-code"
        assert body["display_name"] == "Main Edge"
        return httpx.Response(
            201,
            json={
                "data": {
                    "device_id": "11111111-1111-1111-1111-111111111111",
                    "credential": "11111111-1111-1111-1111-111111111111.secret",
                    "heartbeat_interval_seconds": 30,
                }
            },
        )

    client = EdgeApiClient(
        "http://backend.test/api/v1",
        transport=httpx.MockTransport(handler),
    )

    result = client.pair(
        pairing_code="pairing-code",
        display_name="Main Edge",
        agent_version="0.1.0",
        platform="win32",
        hostname="edge-01",
    )

    assert result.device_id == "11111111-1111-1111-1111-111111111111"
    assert result.heartbeat_interval_seconds == 30


def test_authenticated_requests_use_bearer_credential() -> None:
    expected = "Bearer 11111111-1111-1111-1111-111111111111.permanent-secret"

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["Authorization"] == expected
        return httpx.Response(200, json={"data": {"status": "online"}})

    client = EdgeApiClient(
        "http://backend.test/api/v1",
        transport=httpx.MockTransport(handler),
    )

    assert client.me(identity())["status"] == "online"


def test_demo_event_uses_isolated_session_endpoint() -> None:
    session_id = "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa"

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == f"/api/v1/edge/demo-sessions/{session_id}/events"
        body = json.loads(request.content)
        assert body["metadata"]["source"] == "approved_demo_video"
        return httpx.Response(
            200,
            json={
                "data": {
                    "ingestion_status": "created",
                    "event": {
                        "id": "bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb",
                    },
                }
            },
        )

    client = EdgeApiClient(
        "http://backend.test/api/v1",
        transport=httpx.MockTransport(handler),
    )
    result = client.ingest_demo_event(
        identity(),
        demo_session_id=session_id,
        payload={
            "edge_event_id": "demo-event-1",
            "metadata": {"source": "approved_demo_video"},
        },
    )

    assert result.ingestion_status == "created"


def test_authentication_and_safe_request_errors() -> None:
    auth_client = EdgeApiClient(
        "http://backend.test/api/v1",
        transport=httpx.MockTransport(lambda _request: httpx.Response(401)),
    )
    request_client = EdgeApiClient(
        "http://backend.test/api/v1",
        transport=httpx.MockTransport(
            lambda _request: httpx.Response(
                400,
                json={"error": {"message": "The pairing code has expired."}},
            )
        ),
    )

    with pytest.raises(EdgeAuthenticationError):
        auth_client.me(identity())
    with pytest.raises(EdgeRequestError, match="pairing code has expired"):
        request_client.pair(
            pairing_code="expired",
            display_name="Edge",
            agent_version="0.1.0",
            platform="linux",
            hostname="edge",
        )


def test_heartbeat_reports_real_queue_depth_and_runtime_health() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        assert body["queue_depth"] == 7
        assert body["health_status"] == "degraded"
        return httpx.Response(
            200,
            json={
                "data": {
                    "acknowledged_at": "2026-07-26T00:00:00Z",
                    "next_heartbeat_interval_seconds": 30,
                    "status": "online",
                }
            },
        )

    client = EdgeApiClient(
        "http://backend.test/api/v1",
        transport=httpx.MockTransport(handler),
    )
    result = client.heartbeat(
        identity(),
        agent_version="0.1.0",
        platform="win32",
        hostname="edge-01",
        uptime_seconds=60,
        queue_depth=7,
        health_status="degraded",
    )

    assert result.status == "online"
