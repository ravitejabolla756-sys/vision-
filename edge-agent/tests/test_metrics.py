from __future__ import annotations

import json
from pathlib import Path

import httpx
from pydantic import SecretStr

from visionguard_edge.client import EdgeApiClient
from visionguard_edge.identity import DeviceIdentity
from visionguard_edge.metrics_outbox import MetricsOutbox


def test_metrics_outbox_survives_restart_and_marks_sent(tmp_path: Path) -> None:
    path = tmp_path / "metrics.sqlite3"
    outbox = MetricsOutbox(path)
    assert outbox.enqueue(
        idempotency_key="metric-1",
        payload={
            "idempotency_key": "metric-1",
            "camera_id": "camera-1",
            "metric_type": "occupancy",
            "bucket_start": "2026-07-13T10:00:00Z",
            "bucket_seconds": 60,
            "value": 4,
            "sample_count": 12,
        },
    )
    restarted = MetricsOutbox(path)
    assert restarted.count_pending() == 1
    queued = restarted.pending()[0]
    assert queued.idempotency_key == "metric-1"
    restarted.mark_sent("metric-1")
    assert restarted.count_pending() == 0


def test_metrics_outbox_failed_rows_remain_retryable(tmp_path: Path) -> None:
    outbox = MetricsOutbox(tmp_path / "metrics.sqlite3")
    outbox.enqueue(idempotency_key="metric-1", payload={"idempotency_key": "metric-1"})
    outbox.mark_failed("metric-1", "temporary")
    queued = outbox.pending()[0]
    assert queued.status == "failed"
    assert queued.attempts == 1
    assert queued.last_error == "temporary"


def test_edge_client_submits_metrics_with_device_auth() -> None:
    seen: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["authorization"] = request.headers.get("Authorization")
        seen["payload"] = json.loads(request.content)
        return httpx.Response(
            200,
            json={
                "data": {
                    "accepted_count": 1,
                    "duplicate_count": 0,
                    "rejected_count": 0,
                    "results": [{"idempotency_key": "metric-1", "status": "accepted"}],
                }
            },
        )

    identity = DeviceIdentity(
        device_id="device-1",
        credential=SecretStr("device-1.secret"),
        heartbeat_interval_seconds=30,
    )
    result = EdgeApiClient(
        base_url="http://backend.test/api/v1",
        transport=httpx.MockTransport(handler),
    ).submit_metrics(identity, metrics=[{"idempotency_key": "metric-1"}])

    assert seen["authorization"] == "Bearer device-1.secret"
    assert seen["payload"] == {"metrics": [{"idempotency_key": "metric-1"}]}
    assert result.accepted_count == 1
