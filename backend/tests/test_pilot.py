from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.core.config import get_settings
from app.db.enums import CameraStatus, EventDataOrigin, EventStatus
from app.db.models import (
    AuditLog,
    Camera,
    CameraHealthReport,
    EdgeHeartbeatSample,
    Event,
    Organization,
)
from app.db.session import get_session_factory
from tests.helpers import csrf_headers, register_owner
from tests.test_edge_pairing import create_pairing_code, edge_headers, pair_device
from tests.test_model_registry import _register_model


def _setup_pilot(
    client: TestClient, *, email: str = "owner@pilot-ops.example.com"
) -> dict[str, Any]:
    owner_id, organization_id = register_owner(client, email=email)
    site_response = client.post(
        "/api/v1/model-registry/sites",
        headers=csrf_headers(client),
        json={"name": "Pilot Campus"},
    )
    assert site_response.status_code == 201, site_response.text
    site_id = uuid.UUID(site_response.json()["data"]["id"])
    _code_id, raw_code = create_pairing_code(client)
    edge_device_id, credential = pair_device(client, raw_code, display_name="Pilot Edge")
    camera_ids: list[uuid.UUID] = []
    for index in range(2):
        response = client.post(
            "/api/v1/cameras",
            headers=csrf_headers(client),
            json={
                "edge_device_id": str(edge_device_id),
                "site_id": str(site_id),
                "name": f"Pilot Camera {index + 1}",
                "location_name": f"Zone {index + 1}",
            },
        )
        assert response.status_code == 201, response.text
        camera_ids.append(uuid.UUID(response.json()["data"]["id"]))
    today = datetime.now(UTC).date()
    payload = {
        "name": "Measured customer pilot",
        "site_id": str(site_id),
        "edge_device_id": str(edge_device_id),
        "camera_ids": [str(item) for item in camera_ids],
        "responsible_operator_ids": [str(owner_id)],
        "enabled_detection_packs": ["people_intelligence", "vehicle_intelligence"],
        "retention_policy": {
            "snapshot_days": 60,
            "clip_days": 30,
            "metadata_days": 365,
        },
        "notification_policy": {
            "channels": ["in_app", "email"],
            "critical_events_immediate": True,
            "response_target_minutes": 15,
        },
        "hardware_profile": {
            "profile": "cpu",
            "cpu": "Recorded test CPU",
            "accelerator": None,
            "ram_gb": 16,
            "operating_system": "Recorded test OS",
        },
        "start_date": (today - timedelta(days=1)).isoformat(),
        "end_date": (today + timedelta(days=7)).isoformat(),
        "status": "active",
        "conversion_state": "evaluating",
        "known_limitations": ["Real-world evaluation remains required."],
    }
    workspace = client.put("/api/v1/pilot/workspace", headers=csrf_headers(client), json=payload)
    assert workspace.status_code == 200, workspace.text
    return {
        "owner_id": owner_id,
        "organization_id": organization_id,
        "site_id": site_id,
        "edge_device_id": edge_device_id,
        "credential": credential,
        "camera_ids": camera_ids,
        "workspace_id": uuid.UUID(workspace.json()["data"]["id"]),
    }


def _event_payload(
    camera_id: uuid.UUID,
    *,
    event_id: str,
    occurred_at: datetime,
    simulated: bool = False,
    person_count: int = 1,
    vehicle_count: int | None = None,
    model_id: str | None = None,
    approved_demo_asset_id: str | None = None,
) -> dict[str, object]:
    metadata: dict[str, object] = {
        "simulated": simulated,
        "source": "edge_simulator" if simulated else "edge_detector",
        "detection_pack": "people_intelligence",
    }
    if vehicle_count is not None:
        metadata["vehicle_count"] = vehicle_count
    if model_id is not None:
        metadata["model_id"] = model_id
    if approved_demo_asset_id is not None:
        metadata["approved_demo_asset_id"] = approved_demo_asset_id
    return {
        "edge_event_id": event_id,
        "camera_id": str(camera_id),
        "event_type": "person",
        "confidence": 0.88,
        "occurred_at": occurred_at.isoformat(),
        "edge_detected_at": occurred_at.isoformat(),
        "person_count": person_count,
        "metadata": metadata,
    }


def _ingest_live_event(
    client: TestClient,
    *,
    credential: str,
    camera_id: uuid.UUID,
    event_id: str,
    occurred_at: datetime,
) -> uuid.UUID:
    response = client.post(
        "/api/v1/edge/events",
        headers=edge_headers(credential),
        json=_event_payload(camera_id, event_id=event_id, occurred_at=occurred_at),
    )
    assert response.status_code == 200, response.text
    assert response.json()["data"]["event"]["data_origin"] == "live"
    return uuid.UUID(response.json()["data"]["event"]["id"])


def test_pilot_metrics_are_measured_date_bounded_and_exclude_demo_and_test(
    client: TestClient, app_schema: None
) -> None:
    setup = _setup_pilot(client)
    settings = get_settings()
    settings.camera_offline_threshold_seconds = 3600
    settings.edge_offline_threshold_seconds = 3600
    settings.approved_demo_asset_ids_raw = "approved-pilot-clip"
    now = datetime.now(UTC).replace(microsecond=0)
    range_start = now - timedelta(hours=1)
    range_end = now + timedelta(hours=1)

    session = get_session_factory()()
    try:
        cameras = list(session.scalars(select(Camera).where(Camera.id.in_(setup["camera_ids"]))))
        for camera in cameras:
            camera.status = CameraStatus.ONLINE
            camera.last_health_report_at = range_end - timedelta(seconds=30)
            session.add_all(
                [
                    CameraHealthReport(
                        organization_id=setup["organization_id"],
                        camera_id=camera.id,
                        edge_device_id=setup["edge_device_id"],
                        status=CameraStatus.ONLINE,
                        received_at=range_start,
                        observed_fps=5.0,
                    ),
                    CameraHealthReport(
                        organization_id=setup["organization_id"],
                        camera_id=camera.id,
                        edge_device_id=setup["edge_device_id"],
                        status=CameraStatus.OFFLINE,
                        received_at=now,
                        observed_fps=0.0,
                    ),
                ]
            )
        session.add_all(
            [
                EdgeHeartbeatSample(
                    organization_id=setup["organization_id"],
                    edge_device_id=setup["edge_device_id"],
                    received_at=range_start,
                    uptime_seconds=100,
                    queue_depth=0,
                    health_status="healthy",
                ),
                EdgeHeartbeatSample(
                    organization_id=setup["organization_id"],
                    edge_device_id=setup["edge_device_id"],
                    received_at=now,
                    uptime_seconds=3700,
                    queue_depth=0,
                    health_status="offline",
                ),
            ]
        )
        session.commit()
    finally:
        session.close()

    event_ids = [
        _ingest_live_event(
            client,
            credential=setup["credential"],
            camera_id=setup["camera_ids"][index % 2],
            event_id=f"live-{index}",
            occurred_at=range_start + timedelta(minutes=10 + index),
        )
        for index in range(3)
    ]
    acknowledgement = client.post(
        f"/api/v1/events/{event_ids[0]}/acknowledge",
        headers=csrf_headers(client),
        json={"note": "Reviewed"},
    )
    assert acknowledgement.status_code == 200
    for event_id, category in zip(
        event_ids, ["correct", "false_positive", "wrong_count"], strict=True
    ):
        response = client.post(
            f"/api/v1/events/{event_id}/feedback",
            headers=csrf_headers(client),
            json={"category": category},
        )
        assert response.status_code == 200, response.text

    test_event = client.post(
        "/api/v1/edge/events",
        headers=edge_headers(setup["credential"]),
        json=_event_payload(
            setup["camera_ids"][0],
            event_id="test-origin",
            occurred_at=range_start + timedelta(minutes=20),
            simulated=True,
        ),
    )
    assert test_event.json()["data"]["event"]["data_origin"] == "test"

    demo_created = client.post(
        "/api/v1/pilot/demo-sessions",
        headers=csrf_headers(client),
        json={
            "approved_asset_id": "approved-pilot-clip",
            "camera_id": str(setup["camera_ids"][0]),
        },
    )
    assert demo_created.status_code == 201, demo_created.text
    demo_id = demo_created.json()["data"]["id"]
    mismatched_demo = client.post(
        f"/api/v1/edge/demo-sessions/{demo_id}/events",
        headers=edge_headers(setup["credential"]),
        json=_event_payload(
            setup["camera_ids"][0],
            approved_demo_asset_id="different-approved-asset",
            event_id="demo-asset-mismatch",
            occurred_at=range_start + timedelta(minutes=24),
            simulated=True,
        ),
    )
    assert mismatched_demo.status_code == 422

    demo_event = client.post(
        f"/api/v1/edge/demo-sessions/{demo_id}/events",
        headers=edge_headers(setup["credential"]),
        json=_event_payload(
            setup["camera_ids"][0],
            approved_demo_asset_id="approved-pilot-clip",
            event_id="demo-origin",
            occurred_at=range_start + timedelta(minutes=25),
            simulated=True,
            person_count=4,
            vehicle_count=2,
        ),
    )
    assert demo_event.status_code == 200, demo_event.text
    assert demo_event.json()["data"]["event"]["data_origin"] == "demo"

    missed = client.post(
        "/api/v1/pilot/missed-event-feedback",
        headers=csrf_headers(client),
        json={
            "camera_id": str(setup["camera_ids"][0]),
            "detection_pack": "people_intelligence",
            "occurred_at": (range_start + timedelta(minutes=30)).isoformat(),
            "context_code": "occlusion",
        },
    )
    assert missed.status_code == 201, missed.text
    unsafe_missed = client.post(
        "/api/v1/pilot/missed-event-feedback",
        headers=csrf_headers(client),
        json={
            "camera_id": str(setup["camera_ids"][0]),
            "detection_pack": "people_intelligence",
            "occurred_at": (range_start + timedelta(minutes=31)).isoformat(),
            "identity": "not-accepted",
        },
    )
    assert unsafe_missed.status_code == 422
    activity = client.post("/api/v1/pilot/activity", headers=csrf_headers(client))
    assert activity.status_code == 200
    assert activity.json()["data"] == {"recorded": True}

    session = get_session_factory()()
    try:
        session.add(
            AuditLog(
                organization_id=setup["organization_id"],
                user_id=setup["owner_id"],
                actor_type="user",
                action="generate_copilot_summary",
                entity_type="event",
                entity_id=event_ids[0],
                request_id="req-pilot-test",
                created_at=now,
            )
        )
        session.commit()
    finally:
        session.close()

    dashboard = client.get(
        "/api/v1/pilot/dashboard",
        params={"from": range_start.isoformat(), "to": range_end.isoformat()},
    )
    assert dashboard.status_code == 200, dashboard.text
    metrics = dashboard.json()["data"]["metrics"]
    assert metrics["camera_count"] == 2
    assert metrics["cameras_connected"] == 2
    assert metrics["events_detected"] == 3
    assert metrics["events_reviewed"] == 3
    assert metrics["correct_detections"] == 1
    assert metrics["false_positives"] == 1
    assert metrics["wrong_counts"] == 1
    assert metrics["missed_event_feedback"] == 1
    assert metrics["weekly_active_operators"] == 1
    assert metrics["copilot_summaries_generated"] == 1
    assert metrics["processing_hours"] == 2.0
    assert metrics["camera_uptime_percent"] == 50.0
    assert metrics["edge_agent_uptime_percent"] == 50.0

    listed = client.get("/api/v1/events")
    listed_ids = {item["id"] for item in listed.json()["data"]}
    assert demo_event.json()["data"]["event"]["id"] not in listed_ids
    assert test_event.json()["data"]["event"]["id"] in listed_ids
    report = client.get(
        "/api/v1/pilot/report.csv",
        params={"from": range_start.isoformat(), "to": range_end.isoformat()},
    )
    assert report.status_code == 200
    assert "verified_events,1" in report.text
    assert "false_positives,1" in report.text
    assert "invented" not in report.text.lower()


def test_pilot_tenant_isolation_date_validation_and_no_seeded_customer_data(
    client: TestClient, app_schema: None
) -> None:
    session = get_session_factory()()
    try:
        assert session.scalar(select(Organization.id)) is None
    finally:
        session.close()
    first = _setup_pilot(client, email="first@pilot-isolation.example.com")
    other_client = TestClient(client.app)
    _setup_pilot(other_client, email="second@pilot-isolation.example.com")
    other_workspace = other_client.get("/api/v1/pilot/workspace")
    assert other_workspace.status_code == 200
    assert other_workspace.json()["data"]["organization_id"] != str(first["organization_id"])

    invalid_range = client.get(
        "/api/v1/pilot/dashboard",
        params={
            "from": datetime.now(UTC).isoformat(),
            "to": (datetime.now(UTC) - timedelta(hours=1)).isoformat(),
        },
    )
    assert invalid_range.status_code == 422
    default_founder = client.get("/api/v1/internal/founder-metrics")
    assert default_founder.status_code == 404


def test_demo_is_labelled_reset_isolated_and_founder_metrics_are_guarded(
    client: TestClient, app_schema: None
) -> None:
    setup = _setup_pilot(client, email="founder@vision-os.example.com")
    settings = get_settings()
    settings.approved_demo_asset_ids_raw = "approved-workflow"
    settings.founder_metrics_enabled = True
    settings.founder_metrics_emails_raw = "founder@vision-os.example.com"
    now = datetime.now(UTC)
    model_id = _register_model(client, "demo-isolation")
    live_id = _ingest_live_event(
        client,
        credential=setup["credential"],
        camera_id=setup["camera_ids"][0],
        event_id="live-reset-control",
        occurred_at=now,
    )
    created = client.post(
        "/api/v1/pilot/demo-sessions",
        headers=csrf_headers(client),
        json={
            "approved_asset_id": "approved-workflow",
            "camera_id": str(setup["camera_ids"][0]),
        },
    )
    demo_id = created.json()["data"]["id"]
    ingested = client.post(
        f"/api/v1/edge/demo-sessions/{demo_id}/events",
        headers=edge_headers(setup["credential"]),
        json=_event_payload(
            setup["camera_ids"][0],
            event_id="demo-reset-event",
            occurred_at=now,
            simulated=True,
            person_count=3,
            vehicle_count=1,
            model_id=model_id,
            approved_demo_asset_id="approved-workflow",
        ),
    )
    demo_event_id = uuid.UUID(ingested.json()["data"]["event"]["id"])
    demo = client.get("/api/v1/pilot/demo")
    feedback = client.post(
        f"/api/v1/events/{demo_event_id}/feedback",
        headers=csrf_headers(client),
        json={"category": "correct"},
    )
    assert feedback.status_code == 200
    model_dashboard = client.get("/api/v1/model-registry/dashboard")
    model_item = next(
        item for item in model_dashboard.json()["data"]["models"] if item["model"]["id"] == model_id
    )
    assert model_item["feedback_distribution"] == {}
    assert demo.status_code == 200
    assert demo.json()["data"]["session"]["label"] == "Demo"
    assert demo.json()["data"]["person_count"] == 3
    assert demo.json()["data"]["vehicle_count"] == 1

    reset = client.post(
        f"/api/v1/pilot/demo-sessions/{demo_id}/reset", headers=csrf_headers(client)
    )
    assert reset.status_code == 200
    assert client.get("/api/v1/pilot/demo").json()["data"]["events"] == []
    session = get_session_factory()()
    try:
        live_event = session.get(Event, live_id)
        demo_event = session.get(Event, demo_event_id)
        assert live_event is not None and live_event.status == EventStatus.NEW
        assert live_event.data_origin == EventDataOrigin.LIVE
        assert demo_event is not None and demo_event.status == EventStatus.ARCHIVED
        assert demo_event.data_origin == EventDataOrigin.DEMO
    finally:
        session.close()

    founder = client.get("/api/v1/internal/founder-metrics")
    assert founder.status_code == 200, founder.text
    data = founder.json()["data"]
    assert data["organizations"] == 1
    assert data["active_pilots"] == 1
    assert set(data["pilot_conversion_state"]) == {
        "not_assessed",
        "evaluating",
        "extension_requested",
        "converted",
        "not_converted",
    }
