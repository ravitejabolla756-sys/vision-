from __future__ import annotations

from fastapi.testclient import TestClient
from pytest import MonkeyPatch

from app.services.readiness import ReadinessService


def test_health_root(client: TestClient) -> None:
    response = client.get("/health")

    assert response.status_code == 200
    body = response.json()
    assert body["data"]["status"] == "ok"
    assert body["meta"]["request_id"]


def test_health_versioned(client: TestClient) -> None:
    response = client.get("/api/v1/health")

    assert response.status_code == 200
    body = response.json()
    assert body["data"]["service"] == "visionguard-backend"
    assert body["meta"]["request_id"]


def test_readiness_success(client: TestClient, monkeypatch: MonkeyPatch) -> None:
    async def fake_run_checks(self: ReadinessService) -> dict[str, object]:
        return {
            "status": "ready",
            "service": "visionguard-backend",
            "components": {"postgresql": "ok", "redis": "ok", "object_storage": "ok"},
        }

    monkeypatch.setattr(ReadinessService, "run_checks", fake_run_checks)

    response = client.get("/api/v1/readiness")

    assert response.status_code == 200
    body = response.json()
    assert body["data"]["status"] == "ready"
    assert body["data"]["components"]["postgresql"] == "ok"
    assert body["meta"]["request_id"]


def test_readiness_failure(client: TestClient, monkeypatch: MonkeyPatch) -> None:
    async def fake_run_checks(self: ReadinessService) -> dict[str, object]:
        return {
            "status": "degraded",
            "service": "visionguard-backend",
            "components": {"postgresql": "error", "redis": "ok", "object_storage": "ok"},
        }

    monkeypatch.setattr(ReadinessService, "run_checks", fake_run_checks)

    response = client.get("/api/v1/readiness")

    assert response.status_code == 503
    body = response.json()
    assert body["data"]["status"] == "degraded"
    assert body["data"]["components"]["postgresql"] == "error"
    assert body["meta"]["request_id"]
