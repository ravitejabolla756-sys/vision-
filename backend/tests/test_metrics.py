from __future__ import annotations

import asyncio
import uuid
from collections.abc import Generator
from datetime import UTC, datetime, timedelta
from typing import cast

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings, reset_settings_cache
from app.db.enums import UserRole
from app.db.models import Event, MetricBucket, MetricDailyRollup, Notification
from app.db.session import get_session_factory
from app.main_state import set_realtime_components
from app.services.realtime import InProcessRealtimeBroker, RealtimeConnectionManager
from tests.helpers import add_staff_user, login, register_owner
from tests.test_cameras import _create_camera
from tests.test_edge_pairing import create_pairing_code, edge_headers, pair_device


@pytest.fixture
def realtime_broker(
    monkeypatch: pytest.MonkeyPatch,
) -> Generator[InProcessRealtimeBroker, None, None]:
    monkeypatch.setenv("VISIONGUARD_ENV", "test")
    monkeypatch.setenv("BACKEND_REALTIME_ENABLED", "true")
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


def _aligned_now(offset_minutes: int = 0) -> datetime:
    now = datetime.now(UTC) + timedelta(minutes=offset_minutes)
    return now.replace(second=0, microsecond=0)


def _pair_camera(client: TestClient) -> tuple[str, uuid.UUID, uuid.UUID]:
    _code_id, raw_code = create_pairing_code(client)
    device_id, credential = pair_device(client, raw_code)
    camera_id = _create_camera(client, device_id)
    return credential, device_id, camera_id


def _metric_payload(
    camera_id: uuid.UUID,
    *,
    key: str = "metric-1",
    metric_type: str = "occupancy",
    bucket_start: datetime | None = None,
    value: int = 5,
    zone_id: uuid.UUID | None = None,
) -> dict[str, object]:
    payload: dict[str, object] = {
        "idempotency_key": key,
        "camera_id": str(camera_id),
        "zone_id": None if zone_id is None else str(zone_id),
        "metric_type": metric_type,
        "bucket_start": (bucket_start or _aligned_now()).isoformat().replace("+00:00", "Z"),
        "bucket_seconds": 60,
        "value": value,
        "sample_count": 12,
    }
    if metric_type == "occupancy":
        payload.update(
            {"minimum_value": max(0, value - 1), "maximum_value": value + 1, "last_value": value}
        )
    return payload


def _ingest_metric(
    client: TestClient,
    credential: str,
    payload: dict[str, object],
) -> dict[str, object]:
    response = client.post(
        "/api/v1/edge/metrics",
        headers=edge_headers(credential),
        json={"metrics": [payload]},
    )
    assert response.status_code == 200, response.text
    return cast(dict[str, object], response.json()["data"])


def test_edge_metric_ingestion_idempotency_and_realtime(
    client: TestClient, app_schema: None, realtime_broker: InProcessRealtimeBroker
) -> None:
    register_owner(client, email="owner@metrics.example.com")
    credential, _device_id, camera_id = _pair_camera(client)
    payload = _metric_payload(camera_id)

    first = _ingest_metric(client, credential, payload)
    duplicate = _ingest_metric(client, credential, payload)
    conflict = client.post(
        "/api/v1/edge/metrics",
        headers=edge_headers(credential),
        json={"metrics": [{**payload, "value": 9, "minimum_value": 8, "maximum_value": 10}]},
    )

    assert first["accepted_count"] == 1
    assert duplicate["duplicate_count"] == 1
    assert conflict.json()["data"]["rejected_count"] == 1
    assert conflict.json()["data"]["results"][0]["code"] == "IDEMPOTENCY_CONFLICT"
    assert [message.type for _org, message in realtime_broker.published] == ["metric.updated"]
    assert "rtsp" not in str(realtime_broker.published[0][1].payload).lower()


def test_metric_ingestion_validates_auth_tenant_camera_zone_and_values(
    client: TestClient, app_schema: None
) -> None:
    register_owner(client, email="owner@metrics-validation.example.com", slug="metrics-a")
    credential, _device_id, camera_id = _pair_camera(client)
    unauthenticated = client.post(
        "/api/v1/edge/metrics",
        json={"metrics": [_metric_payload(camera_id)]},
    )
    staff_attempt = client.post(
        "/api/v1/edge/metrics",
        json={"metrics": [_metric_payload(camera_id, key="staff")]},
    )
    invalid_counter = client.post(
        "/api/v1/edge/metrics",
        headers=edge_headers(credential),
        json={
            "metrics": [
                {
                    **_metric_payload(camera_id, key="bad-counter", metric_type="entries"),
                    "minimum_value": 0,
                }
            ]
        },
    )
    too_old = client.post(
        "/api/v1/edge/metrics",
        headers=edge_headers(credential),
        json={
            "metrics": [
                _metric_payload(
                    camera_id,
                    key="old",
                    bucket_start=_aligned_now() - timedelta(days=120),
                )
            ]
        },
    )

    other = TestClient(client.app)
    register_owner(other, email="owner@metrics-other.example.com", slug="metrics-b")
    _other_credential, _other_device_id, other_camera_id = _pair_camera(other)
    cross_tenant = client.post(
        "/api/v1/edge/metrics",
        headers=edge_headers(credential),
        json={"metrics": [_metric_payload(other_camera_id, key="cross")]},
    )

    assert unauthenticated.status_code == 401
    assert staff_attempt.status_code == 401
    assert invalid_counter.status_code == 422
    assert too_old.json()["data"]["rejected_count"] == 1
    assert too_old.json()["data"]["results"][0]["code"] == "METRIC_BUCKET_TOO_OLD"
    assert cross_tenant.json()["data"]["results"][0]["code"] == "CAMERA_NOT_FOUND"


def test_metric_ingestion_rejects_logical_duplicate_with_different_key(
    client: TestClient, app_schema: None
) -> None:
    register_owner(client, email="owner@metrics-logical.example.com")
    credential, _device_id, camera_id = _pair_camera(client)
    bucket_start = _aligned_now()
    first = _metric_payload(camera_id, key="logical-a", bucket_start=bucket_start)
    second = _metric_payload(camera_id, key="logical-b", bucket_start=bucket_start)

    accepted = _ingest_metric(client, credential, first)
    duplicate = _ingest_metric(client, credential, second)

    assert accepted["accepted_count"] == 1
    assert duplicate["duplicate_count"] == 1
    results = cast(list[dict[str, object]], duplicate["results"])
    assert results[0]["code"] == "LOGICAL_DUPLICATE"

    session: Session = get_session_factory()()
    try:
        buckets = list(session.scalars(select(MetricBucket)))
        assert len(buckets) == 1
        assert buckets[0].logical_key.endswith(":occupancy:" + bucket_start.isoformat() + ":60")
    finally:
        session.close()


def test_staff_metric_current_summary_timeseries_breakdown_and_roles(
    client: TestClient, app_schema: None
) -> None:
    _owner_id, organization_id = register_owner(
        client,
        email="owner@metrics-read.example.com",
        slug="metrics-read",
    )
    credential, _device_id, camera_id = _pair_camera(client)
    start = _aligned_now(-3)
    _ingest_metric(
        client, credential, _metric_payload(camera_id, key="occ-1", bucket_start=start, value=4)
    )
    _ingest_metric(
        client,
        credential,
        _metric_payload(
            camera_id, key="entries-1", metric_type="entries", bucket_start=start, value=3
        ),
    )
    _ingest_metric(
        client,
        credential,
        _metric_payload(
            camera_id,
            key="exits-1",
            metric_type="exits",
            bucket_start=start + timedelta(minutes=1),
            value=1,
        ),
    )

    viewer_email = "viewer@metrics-read.example.com"
    add_staff_user(organization_id, email=viewer_email, role=UserRole.VIEWER)
    login(client, email=viewer_email, organization_slug="metrics-read")
    params = {
        "from": (start - timedelta(minutes=1)).isoformat().replace("+00:00", "Z"),
        "to": (start + timedelta(minutes=5)).isoformat().replace("+00:00", "Z"),
    }
    current = client.get("/api/v1/metrics/current")
    summary = client.get("/api/v1/metrics/summary", params=params)
    timeseries = client.get(
        "/api/v1/metrics/timeseries",
        params={**params, "metric_type": "entries", "interval_seconds": 60},
    )
    breakdown = client.get("/api/v1/metrics/breakdown", params={**params, "group_by": "camera"})

    assert current.status_code == 200
    assert current.json()["data"]["sources"][0]["entries_today"] == 3
    assert summary.json()["data"]["occupancy_average"] == 4
    assert summary.json()["data"]["total_entries"] == 3
    assert summary.json()["data"]["total_exits"] == 1
    assert timeseries.json()["data"]["points"][0]["value"] == 3
    assert breakdown.json()["data"]["items"][0]["group_id"] == str(camera_id)


def test_metric_rollup_retention_and_no_event_or_notification_side_effects(
    client: TestClient, app_schema: None
) -> None:
    register_owner(client, email="owner@metrics-rollup.example.com")
    credential, _device_id, camera_id = _pair_camera(client)
    payload = _metric_payload(camera_id, bucket_start=_aligned_now(-1))
    _ingest_metric(client, credential, payload)

    session: Session = get_session_factory()()
    try:
        from app.core.config import get_settings
        from app.services.metrics import MetricService

        first = MetricService(session=session, settings=get_settings()).run_maintenance_once(
            worker_id="test"
        )
        second = MetricService(session=session, settings=get_settings()).run_maintenance_once(
            worker_id="test"
        )
        assert first.rollups_upserted == 1
        assert second.rollups_upserted == 0
        assert session.scalar(select(MetricDailyRollup)) is not None
        assert session.scalar(select(MetricBucket)) is not None
        assert session.scalar(select(Event)) is None
        assert session.scalar(select(Notification)) is None
    finally:
        session.close()
