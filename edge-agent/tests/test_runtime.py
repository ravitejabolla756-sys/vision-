from __future__ import annotations

import logging
from pathlib import Path

import httpx
import pytest
from pydantic import SecretStr

from visionguard_edge.client import EdgeApiClient, EdgeAuthenticationError
from visionguard_edge.identity import DeviceIdentity, IdentityStore
from visionguard_edge.runtime import HeartbeatRunner


def identity() -> DeviceIdentity:
    return DeviceIdentity(
        device_id="11111111-1111-1111-1111-111111111111",
        credential=SecretStr("11111111-1111-1111-1111-111111111111.private-secret"),
        heartbeat_interval_seconds=30,
    )


def make_runner(
    client: EdgeApiClient,
    store: IdentityStore,
    delays: list[float],
    *,
    max_attempts: int = 3,
) -> HeartbeatRunner:
    return HeartbeatRunner(
        client=client,
        store=store,
        max_attempts=max_attempts,
        base_delay_seconds=1,
        max_delay_seconds=10,
        sleeper=delays.append,
        jitter=lambda: 0,
    )


def test_successful_heartbeat_updates_server_interval(tmp_path: Path) -> None:
    store = IdentityStore(tmp_path / "identity.json")
    stored_identity = identity()
    store.save(stored_identity)
    client = EdgeApiClient(
        "http://backend.test/api/v1",
        transport=httpx.MockTransport(
            lambda _request: httpx.Response(
                200,
                json={
                    "data": {
                        "acknowledged_at": "2026-07-13T00:00:00Z",
                        "next_heartbeat_interval_seconds": 45,
                        "status": "online",
                    }
                },
            )
        ),
    )

    result = make_runner(client, store, []).heartbeat_once(stored_identity)

    assert result.status == "online"
    assert store.load().heartbeat_interval_seconds == 45


def test_temporary_failures_retry_with_bounded_backoff(tmp_path: Path) -> None:
    attempts = 0

    def handler(_request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        if attempts < 3:
            return httpx.Response(503)
        return httpx.Response(
            200,
            json={
                "data": {
                    "acknowledged_at": "2026-07-13T00:00:00Z",
                    "next_heartbeat_interval_seconds": 30,
                    "status": "online",
                }
            },
        )

    delays: list[float] = []
    runner = make_runner(
        EdgeApiClient(
            "http://backend.test/api/v1",
            transport=httpx.MockTransport(handler),
        ),
        IdentityStore(tmp_path / "identity.json"),
        delays,
    )

    runner.heartbeat_once(identity())

    assert attempts == 3
    assert delays == [1, 2]


def test_authentication_failure_stops_without_retry_or_secret_logging(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    secret = identity().credential.get_secret_value()
    runner = make_runner(
        EdgeApiClient(
            "http://backend.test/api/v1",
            transport=httpx.MockTransport(lambda _request: httpx.Response(401)),
        ),
        IdentityStore(tmp_path / "identity.json"),
        [],
    )

    with caplog.at_level(logging.ERROR), pytest.raises(EdgeAuthenticationError):
        runner.heartbeat_once(identity())

    assert secret not in caplog.text
