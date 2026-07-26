from __future__ import annotations

import uuid

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import AuditLog, EventFeedback, ModelDeploymentAssignment
from app.db.session import get_session_factory
from tests.helpers import csrf_headers, register_owner
from tests.test_cameras import _create_camera
from tests.test_edge_pairing import create_pairing_code, edge_headers, pair_device
from tests.test_events import _event_payload


def _model_payload(tag: str) -> dict[str, object]:
    digest = (tag.encode().hex() * 64)[:64].ljust(64, "0")
    return {
        "model_name": f"vision-{tag}",
        "model_type": "object_detection",
        "version": "2026.07.1",
        "sha256": digest,
        "runtime": "onnxruntime",
        "input_shape": [1, 3, 640, 640],
        "output_contract": {
            "format": "detections_v1",
            "fields": ["class_id", "score", "bbox_xyxy"],
        },
        "supported_classes": ["person", "motorcycle"],
        "license": "Apache-2.0",
        "dataset_version": "licensed-set-2026.07",
        "target_hardware": ["cpu-x86_64", "cuda-sm86"],
    }


def _register_model(client: TestClient, tag: str) -> str:
    response = client.post(
        "/api/v1/model-registry/models",
        headers=csrf_headers(client),
        json=_model_payload(tag),
    )
    assert response.status_code == 201, response.text
    return response.json()["data"]["id"]


def _transition(client: TestClient, model_id: str, target: str) -> None:
    payload: dict[str, object] = {"target_status": target}
    if target == "evaluated":
        payload.update(
            {
                "evaluation_report_version": "eval-2026.07",
                "evaluation_evidence": {
                    "report_id": "eval-2026.07",
                    "labelled_samples": 240,
                    "approved_dataset_license": True,
                },
            }
        )
    response = client.post(
        f"/api/v1/model-registry/models/{model_id}/transitions",
        headers=csrf_headers(client),
        json=payload,
    )
    assert response.status_code == 200, response.text


def _approve_model(client: TestClient, model_id: str) -> None:
    for state in ("evaluated", "shadow", "canary", "approved"):
        _transition(client, model_id, state)


def _pair_camera(client: TestClient) -> tuple[str, str, str]:
    _code_id, code = create_pairing_code(client)
    device_id, credential = pair_device(client, code)
    camera_id = _create_camera(client, device_id)
    return str(device_id), credential, str(camera_id)


def _assign(
    client: TestClient,
    *,
    model_id: str,
    detection_pack: str,
    scope: str,
    rollout_mode: str,
    target_id: str | None = None,
) -> dict[str, object]:
    payload: dict[str, object] = {
        "model_id": model_id,
        "detection_pack": detection_pack,
        "scope": scope,
        "rollout_mode": rollout_mode,
    }
    if target_id is not None:
        payload[f"{scope}_id"] = target_id
    response = client.post(
        "/api/v1/model-registry/assignments",
        headers=csrf_headers(client),
        json=payload,
    )
    assert response.status_code == 201, response.text
    return response.json()["data"]


def test_registry_safe_metadata_release_audit_and_tenant_isolation(
    client: TestClient, app_schema: None
) -> None:
    _owner_id, organization_id = register_owner(
        client, email="owner@models-a.example.com", slug="models-a"
    )
    unsafe = _model_payload("unsafe")
    unsafe["weights"] = "base64:never-store-this"
    rejected = client.post(
        "/api/v1/model-registry/models",
        headers=csrf_headers(client),
        json=unsafe,
    )
    model_id = _register_model(client, "registry-a")
    invalid_transition = client.post(
        f"/api/v1/model-registry/models/{model_id}/transitions",
        headers=csrf_headers(client),
        json={"target_status": "shadow"},
    )
    missing_evidence = client.post(
        f"/api/v1/model-registry/models/{model_id}/transitions",
        headers=csrf_headers(client),
        json={"target_status": "evaluated"},
    )
    _transition(client, model_id, "evaluated")

    assert rejected.status_code == 422
    assert invalid_transition.status_code == 409
    assert missing_evidence.status_code == 422

    other = TestClient(client.app)
    register_owner(other, email="owner@models-b.example.com", slug="models-b")
    assert other.get(f"/api/v1/model-registry/models/{model_id}").status_code == 404
    assert other.get("/api/v1/model-registry/models").json()["data"] == []

    session: Session = get_session_factory()()
    try:
        actions = set(
            session.scalars(
                select(AuditLog.action).where(AuditLog.organization_id == organization_id)
            )
        )
        assert {"model_registered", "model_release_status_changed"} <= actions
    finally:
        session.close()


def test_scoped_rollouts_shadow_canary_edge_config_and_rollback(
    client: TestClient, app_schema: None
) -> None:
    _owner_id, organization_id = register_owner(
        client, email="owner@rollout.example.com", slug="rollout"
    )
    device_id, credential, camera_id = _pair_camera(client)
    site = client.post(
        "/api/v1/model-registry/sites",
        headers=csrf_headers(client),
        json={"name": "Main Campus"},
    )
    assert site.status_code == 201
    site_id = site.json()["data"]["id"]
    camera_update = client.patch(
        f"/api/v1/cameras/{camera_id}",
        headers=csrf_headers(client),
        json={"site_id": site_id},
    )
    assert camera_update.status_code == 200

    baseline_id = _register_model(client, "baseline")
    candidate_id = _register_model(client, "candidate")
    _approve_model(client, baseline_id)
    _approve_model(client, candidate_id)

    _assign(
        client,
        model_id=baseline_id,
        detection_pack="fight",
        scope="organization",
        rollout_mode="active",
    )
    previous = _assign(
        client,
        model_id=baseline_id,
        detection_pack="helmet",
        scope="site",
        rollout_mode="active",
        target_id=site_id,
    )
    current = _assign(
        client,
        model_id=candidate_id,
        detection_pack="helmet",
        scope="site",
        rollout_mode="active",
        target_id=site_id,
    )
    _assign(
        client,
        model_id=candidate_id,
        detection_pack="fire_smoke",
        scope="edge_device",
        rollout_mode="active",
        target_id=device_id,
    )
    first_canary = _assign(
        client,
        model_id=candidate_id,
        detection_pack="fall",
        scope="camera",
        rollout_mode="canary",
        target_id=camera_id,
    )
    shadow = _assign(
        client,
        model_id=candidate_id,
        detection_pack="fight",
        scope="camera",
        rollout_mode="shadow",
        target_id=camera_id,
    )
    invalid_canary = client.post(
        "/api/v1/model-registry/assignments",
        headers=csrf_headers(client),
        json={
            "model_id": candidate_id,
            "detection_pack": "fall",
            "scope": "organization",
            "rollout_mode": "canary",
        },
    )

    config = client.get("/api/v1/edge/config", headers=edge_headers(credential))
    assignments = config.json()["data"]["cameras"][0]["model_assignments"]
    lanes = {(item["detection_pack"], item["rollout_mode"]): item for item in assignments}
    assert config.status_code == 200
    assert lanes[("helmet", "active")]["model_id"] == candidate_id
    assert lanes[("fight", "shadow")]["alerts_enabled"] is False
    assert lanes[("fight", "active")]["alerts_enabled"] is True
    assert lanes[("fire_smoke", "active")]["model_id"] == candidate_id
    assert lanes[("fall", "canary")]["alerts_enabled"] is True
    assert "weights" not in config.text and "artifact_uri" not in config.text
    assert invalid_canary.status_code == 422
    assert shadow["alerts_enabled"] is False

    canary_rollback = client.post(
        f"/api/v1/model-registry/assignments/{first_canary['id']}/rollback",
        headers=csrf_headers(client),
    )
    assert canary_rollback.status_code == 200
    assert canary_rollback.json()["data"]["is_active"] is False
    after_canary_rollback = client.get("/api/v1/edge/config", headers=edge_headers(credential))
    assert all(
        item["detection_pack"] != "fall"
        for item in after_canary_rollback.json()["data"]["cameras"][0]["model_assignments"]
    )
    rolled_back = client.post(
        f"/api/v1/model-registry/assignments/{current['id']}/rollback",
        headers=csrf_headers(client),
    )
    assert rolled_back.status_code == 200
    restored = rolled_back.json()["data"]
    assert restored["model_id"] == baseline_id
    assert restored["rollback_of_assignment_id"] == current["id"]
    assert current["supersedes_assignment_id"] == previous["id"]

    refreshed = client.get("/api/v1/edge/config", headers=edge_headers(credential))
    refreshed_items = refreshed.json()["data"]["cameras"][0]["model_assignments"]
    helmet = next(item for item in refreshed_items if item["detection_pack"] == "helmet")
    assert helmet["model_id"] == baseline_id
    _transition(client, candidate_id, "deprecated")
    _transition(client, candidate_id, "revoked")
    revoked_config = client.get("/api/v1/edge/config", headers=edge_headers(credential))
    revoked_items = revoked_config.json()["data"]["cameras"][0]["model_assignments"]
    assert all(item["model_id"] != candidate_id for item in revoked_items)
    revoked_model = client.get(f"/api/v1/model-registry/models/{candidate_id}")
    assert revoked_model.json()["data"]["release_status"] == "revoked"

    session: Session = get_session_factory()()
    try:
        db_current = session.get(ModelDeploymentAssignment, uuid.UUID(current["id"]))
        assert db_current is not None and db_current.is_active is False
        actions = set(
            session.scalars(
                select(AuditLog.action).where(AuditLog.organization_id == organization_id)
            )
        )
        assert {"model_assignment_created", "model_assignment_rolled_back"} <= actions
    finally:
        session.close()


def test_feedback_performance_dashboard_and_edge_report_idempotency(
    client: TestClient, app_schema: None
) -> None:
    _owner_id, organization_id = register_owner(
        client, email="owner@feedback.example.com", slug="feedback"
    )
    _device_id, credential, camera_id = _pair_camera(client)
    model_id = _register_model(client, "measured")
    unmeasured_id = _register_model(client, "unmeasured")
    _approve_model(client, model_id)
    assignment = _assign(
        client,
        model_id=model_id,
        detection_pack="people",
        scope="camera",
        rollout_mode="active",
        target_id=camera_id,
    )

    event_payload = _event_payload(uuid.UUID(camera_id), edge_event_id="evt-model-feedback")
    event_payload["metadata"] = {
        "simulated": False,
        "source": "edge_detector",
        "model_id": model_id,
        "model_assignment_id": assignment["id"],
        "model_version": "2026.07.1",
    }
    event_response = client.post(
        "/api/v1/edge/events",
        headers=edge_headers(credential),
        json=event_payload,
    )
    assert event_response.status_code == 200, event_response.text
    event_id = event_response.json()["data"]["event"]["id"]

    first_feedback = client.post(
        f"/api/v1/events/{event_id}/feedback",
        headers=csrf_headers(client),
        json={"category": "false_positive"},
    )
    corrected_feedback = client.post(
        f"/api/v1/events/{event_id}/feedback",
        headers=csrf_headers(client),
        json={"category": "correct"},
    )
    unsafe_feedback = client.post(
        f"/api/v1/events/{event_id}/feedback",
        headers=csrf_headers(client),
        json={"category": "correct", "identity": "student-name"},
    )
    free_text_feedback = client.post(
        f"/api/v1/events/{event_id}/feedback",
        headers=csrf_headers(client),
        json={"category": "correct", "note": "A student name must not be stored"},
    )
    assert first_feedback.status_code == 200
    assert corrected_feedback.status_code == 200
    assert corrected_feedback.json()["data"]["model_id"] == model_id
    assert unsafe_feedback.status_code == 422
    assert free_text_feedback.status_code == 422

    invalid_metric = client.post(
        "/api/v1/model-registry/performance-reports",
        headers=csrf_headers(client),
        json={
            "source_report_id": "invalid-without-labels",
            "model_id": model_id,
            "source": "evaluation",
            "window_start": "2026-07-01T00:00:00Z",
            "window_end": "2026-07-02T00:00:00Z",
            "camera_count": 1,
            "precision": 0.9,
        },
    )
    assert invalid_metric.status_code == 422

    report = {
        "source_report_id": "edge-report-2026-07-26-001",
        "model_id": model_id,
        "assignment_id": assignment["id"],
        "camera_id": camera_id,
        "source": "production",
        "window_start": "2026-07-25T00:00:00Z",
        "window_end": "2026-07-26T00:00:00Z",
        "labelled_sample_count": 120,
        "camera_count": 1,
        "camera_hours": 24.0,
        "precision": 0.92,
        "recall": 0.88,
        "count_mae": 0.3,
        "false_alerts_per_camera_hour": 0.04,
        "event_delay_ms": 640.0,
        "inference_latency_ms": 35.0,
        "hardware": {"accelerator": "RTX A2000", "runtime": "onnxruntime"},
        "regression_metrics": {"precision_delta": -0.01},
    }
    wrong_shadow_report = client.post(
        "/api/v1/edge/model-performance",
        headers=edge_headers(credential),
        json={
            **report,
            "source_report_id": "edge-report-wrong-shadow",
            "source": "shadow",
        },
    )
    forbidden_edge_evaluation = client.post(
        "/api/v1/edge/model-performance",
        headers=edge_headers(credential),
        json={
            **report,
            "source_report_id": "edge-report-forbidden-evaluation",
            "source": "evaluation",
        },
    )
    assert wrong_shadow_report.status_code == 422
    assert forbidden_edge_evaluation.status_code == 422
    first_report = client.post(
        "/api/v1/edge/model-performance",
        headers=edge_headers(credential),
        json=report,
    )
    duplicate_report = client.post(
        "/api/v1/edge/model-performance",
        headers=edge_headers(credential),
        json=report,
    )
    assert first_report.status_code == 200, first_report.text
    assert duplicate_report.json()["data"]["id"] == first_report.json()["data"]["id"]

    dashboard = client.get("/api/v1/model-registry/dashboard")
    assert dashboard.status_code == 200
    data = dashboard.json()["data"]
    items = {item["model"]["id"]: item for item in data["models"]}
    assert items[model_id]["latest_report"]["precision"] == 0.92
    assert items[model_id]["latest_report"]["false_alerts_per_camera_hour"] == 0.04
    assert items[model_id]["feedback_distribution"] == {"correct": 1}
    assert items[model_id]["regressions"] == {"precision_delta": -0.01}
    assert items[unmeasured_id]["latest_report"] is None
    assert data["measured_report_count"] == 1

    session: Session = get_session_factory()()
    try:
        feedback_rows = list(
            session.scalars(
                select(EventFeedback).where(EventFeedback.organization_id == organization_id)
            )
        )
        assert len(feedback_rows) == 1
        actions = set(
            session.scalars(
                select(AuditLog.action).where(AuditLog.organization_id == organization_id)
            )
        )
        assert {
            "event_model_feedback_recorded",
            "model_performance_report_recorded",
        } <= actions
    finally:
        session.close()

    other = TestClient(client.app)
    register_owner(other, email="owner@feedback-other.example.com", slug="feedback-other")
    cross_tenant = other.post(
        f"/api/v1/events/{event_id}/feedback",
        headers=csrf_headers(other),
        json={"category": "uncertain"},
    )
    assert cross_tenant.status_code == 404
