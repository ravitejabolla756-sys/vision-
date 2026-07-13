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
