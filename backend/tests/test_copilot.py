from __future__ import annotations

import json
import urllib.request
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.dependencies.auth import UserRole
from app.db.models import AuditLog, Event
from app.services.copilot import (
    CopilotResponse,
    CopilotService,
    FakeCopilotProvider,
    OllamaCopilotProvider,
)
from tests.test_alerts_notifications import (
    _create_rule,
    _ingest_event,
    _pair_camera_and_zone,
    add_staff_user,
    get_session_factory,
    register_owner,
)


def test_ollama_provider_request_construction(monkeypatch: Any) -> None:
    """Verify correct Ollama request body construction and parameters."""
    captured_reqs = []

    class MockResponse:
        def __init__(self) -> None:
            self.data = json.dumps(
                {
                    "message": {
                        "content": json.dumps(
                            {
                                "summary": "Mock summary",
                                "severity": "medium",
                                "requires_human_review": True,
                                "recommended_actions": ["Action 1"],
                                "trigger_explanation": ["Trigger 1"],
                                "limitations": ["Limit 1"],
                                "confidence_note": (
                                    "The local detector reported confidence 0.88. This is "
                                    "a model-specific score and does not guarantee "
                                    "real-world accuracy."
                                ),
                            }
                        )
                    }
                }
            ).encode("utf-8")

        def read(self) -> bytes:
            return self.data

        def __enter__(self) -> MockResponse:
            return self

        def __exit__(self, exc_type, exc_val, exc_tb) -> None:
            pass

    def mock_urlopen(req: urllib.request.Request, *args: Any, **kwargs: Any) -> MockResponse:
        captured_reqs.append(req)
        return MockResponse()

    monkeypatch.setattr(urllib.request, "urlopen", mock_urlopen)

    provider = OllamaCopilotProvider(ollama_url="http://mock-ollama:11434", model_name="qwen3:4b")
    payload = {"detector_confidence": 0.88, "event_type": "crowd"}
    _ = provider.generate_summary("crowd", payload)

    assert len(captured_reqs) == 1
    req = captured_reqs[0]
    assert req.full_url == "http://mock-ollama:11434/api/chat"
    assert req.method == "POST"

    body = json.loads(req.data.decode("utf-8"))
    assert body["model"] == "qwen3:4b"
    assert body["stream"] is False
    assert body["options"]["temperature"] == 0

    # PHASE 11A REGRESSION: think=False must be present so qwen3 (which reports
    # "thinking" as a capability) does not embed <think>...</think> blocks.
    assert body["think"] is False, "think=False is mandatory for qwen3 thinking suppression"

    # Assert JSON Schema is included in the format field
    assert body["format"]["type"] == "object"
    assert "summary" in body["format"]["properties"]
    assert body["format"]["additionalProperties"] is False

    # Assert runtime system prompt contains all safety rules
    system_message = body["messages"][0]["content"]
    assert "Vision OS Safety Copilot" in system_message
    assert "Do not interpret detector confidence as calibrated probability" in system_message
    assert "Always require human verification" in system_message
    assert "Do not recommend weakening" in system_message
    assert "Do not identify individuals" in system_message


def test_ollama_provider_does_not_read_thinking_field(monkeypatch: Any) -> None:
    """Verify the provider never reads, stores, or returns message.thinking."""

    class MockResponseWithThinking:
        def __init__(self) -> None:
            self.data = json.dumps(
                {
                    "message": {
                        # thinking field must never be accessed
                        "thinking": "Internal secret reasoning: camera at 127.0.0.1:8554",
                        "content": json.dumps(
                            {
                                "summary": "Crowd detected.",
                                "severity": "low",
                                "requires_human_review": True,
                                "recommended_actions": ["Monitor area"],
                                "trigger_explanation": ["Crowd count exceeded threshold"],
                                "limitations": ["Low resolution"],
                                "confidence_note": (
                                    "The local detector reported confidence 0.77. "
                                    "This is a model-specific score and does not guarantee "
                                    "real-world accuracy."
                                ),
                            }
                        ),
                    }
                }
            ).encode("utf-8")

        def read(self) -> bytes:
            return self.data

        def __enter__(self) -> MockResponseWithThinking:
            return self

        def __exit__(self, exc_type, exc_val, exc_tb) -> None:
            pass

    def mock_urlopen(
        req: urllib.request.Request, *args: Any, **kwargs: Any
    ) -> MockResponseWithThinking:
        return MockResponseWithThinking()

    monkeypatch.setattr(urllib.request, "urlopen", mock_urlopen)

    provider = OllamaCopilotProvider(ollama_url="http://mock-ollama:11434", model_name="qwen3:4b")
    result = provider.generate_summary("crowd", {"detector_confidence": 0.77})

    # The returned string must be valid content JSON – not the thinking field
    parsed = json.loads(result)
    assert parsed["summary"] == "Crowd detected."
    # Confirm the thinking field value is never leaked into the returned content
    assert "Internal secret reasoning" not in result
    assert "127.0.0.1:8554" not in result


def test_copilot_response_validation() -> None:
    """Verify strict Pydantic schema validation, including reasoning tag rejection

    and forced human review.
    """
    # 1. Valid data
    valid_data = {
        "summary": "Valid summary description.",
        "severity": "high",
        "requires_human_review": True,
        "recommended_actions": ["action 1"],
        "trigger_explanation": ["trigger 1"],
        "limitations": ["limit 1"],
        "confidence_note": (
            "The local detector reported confidence 0.88. This is a model-specific "
            "score and does not guarantee real-world accuracy."
        ),
    }
    resp = CopilotResponse.model_validate(valid_data)
    assert resp.severity == "high"
    assert resp.requires_human_review is True

    # 2. Rejecting invalid severity
    invalid_severity = dict(valid_data, severity="extreme")
    with pytest.raises(ValueError):
        CopilotResponse.model_validate(invalid_severity)

    # 3. Rejecting extra fields
    extra_field = dict(valid_data, extra_junk="forbidden")
    with pytest.raises(ValueError):
        CopilotResponse.model_validate(extra_field)

    # 4. requires_human_review remains true even if LLM returns false
    llm_false = dict(valid_data, requires_human_review=False)
    resp_false = CopilotResponse.model_validate(llm_false)
    assert resp_false.requires_human_review is True  # Validator overrides to True


def test_copilot_endpoint_tenant_isolation_rbac_caching_and_audit_logging(
    client: TestClient, app_schema: None, monkeypatch: Any
) -> None:
    """Test full endpoint integration: isolation, RBAC, caching, and audit logging."""
    # 1. Register owner & staff
    _owner_id, organization_id = register_owner(
        client,
        email="owner@copilot.example.com",
        slug="copilot",
    )
    operator_id = add_staff_user(
        organization_id,
        email="operator@copilot.example.com",
        role=UserRole.OPERATOR,
    )
    credential, camera_id, zone_id = _pair_camera_and_zone(client)
    _ = _create_rule(
        client,
        recipient_id=operator_id,
        camera_ids=[camera_id],
        zone_ids=[zone_id],
    )

    event_id = _ingest_event(
        client,
        credential=credential,
        camera_id=camera_id,
        zone_id=zone_id,
    )

    # Mock provider calls
    fake_provider = FakeCopilotProvider()

    # Enable copilot in settings and patch get_settings for the duration of this test
    settings_obj = __import__("app.core.config", fromlist=["get_settings"]).get_settings()
    monkeypatch.setattr(settings_obj, "copilot_enabled", True)
    monkeypatch.setattr("app.api.routes.events.get_settings", lambda: settings_obj)

    # We monkeypatch the provider inside CopilotService to use FakeCopilotProvider
    def mock_service_init(self, settings: Any, provider: Any = None) -> None:
        self.settings = settings
        self.provider = fake_provider

    monkeypatch.setattr(CopilotService, "__init__", mock_service_init)

    # 2. Login as Operator
    login_resp = client.post(
        "/api/v1/auth/login",
        json={"email": "operator@copilot.example.com", "password": "Password1"},
    )
    assert login_resp.status_code == 200
    csrf_token = login_resp.json()["data"]["csrf_token"]

    # 3. Call summary endpoint successfully
    summary_resp = client.post(
        f"/api/v1/events/{event_id}/copilot-summary",
        headers={"X-CSRF-Token": csrf_token},
        json={"force_regenerate": False},
    )
    assert summary_resp.status_code == 200
    data = summary_resp.json()["data"]
    assert "summary" in data
    assert data["requires_human_review"] is True
    session = get_session_factory()()
    try:
        event = session.get(Event, event_id)
        assert event is not None
        event_conf = event.confidence
    finally:
        session.close()
    assert f"confidence {event_conf}" in data["confidence_note"]

    # 4. Verify Caching
    # Change fake response to verify it returns cached response instead of calling provider again
    fake_provider.response_json["summary"] = "New summary description"
    summary_resp_2 = client.post(
        f"/api/v1/events/{event_id}/copilot-summary",
        headers={"X-CSRF-Token": csrf_token},
        json={"force_regenerate": False},
    )
    assert (
        summary_resp_2.json()["data"]["summary"] == "Mock summary of crowd event."
    )  # Returns cached value

    # 5. Verify Explicit Regeneration
    summary_resp_3 = client.post(
        f"/api/v1/events/{event_id}/copilot-summary",
        headers={"X-CSRF-Token": csrf_token},
        json={"force_regenerate": True},
    )
    assert (
        summary_resp_3.json()["data"]["summary"] == "New summary description"
    )  # Returns regenerated value

    # 6. Verify Audit Logging
    session: Session = get_session_factory()()
    try:
        logs = list(
            session.scalars(
                select(AuditLog).where(
                    AuditLog.organization_id == organization_id,
                    AuditLog.action == "generate_copilot_summary",
                )
            )
        )
        assert len(logs) > 0
        assert logs[0].entity_id == event_id
        assert logs[0].user_id == operator_id
    finally:
        session.close()

    # 7. Tenant Isolation check: Login as different organization and try to access event summary
    _other_owner_id, other_organization_id = register_owner(
        client,
        email="other@copilot.example.com",
        slug="other-copilot",
    )
    other_login_resp = client.post(
        "/api/v1/auth/login",
        json={"email": "other@copilot.example.com", "password": "Password1"},
    )
    other_csrf_token = other_login_resp.json()["data"]["csrf_token"]

    isolation_resp = client.post(
        f"/api/v1/events/{event_id}/copilot-summary",
        headers={"X-CSRF-Token": other_csrf_token},
        json={"force_regenerate": False},
    )
    assert isolation_resp.status_code == 404  # Event not found for this tenant!


def test_copilot_disabled_returns_safe_503(
    client: TestClient, app_schema: None, monkeypatch: Any
) -> None:
    """When copilot_enabled=False the endpoint must return 503 without leaking internals."""
    from app.core.config import get_settings

    settings = get_settings()
    monkeypatch.setattr(settings, "copilot_enabled", False)

    # patch get_settings to return the modified settings object
    monkeypatch.setattr("app.api.routes.events.get_settings", lambda: settings)

    _owner_id, _org_id = register_owner(
        client,
        email="owner@copilot-disabled.example.com",
        slug="copilot-disabled",
    )
    login_resp = client.post(
        "/api/v1/auth/login",
        json={"email": "owner@copilot-disabled.example.com", "password": "Password1"},
    )
    csrf_token = login_resp.json()["data"]["csrf_token"]

    resp = client.post(
        "/api/v1/events/00000000-0000-0000-0000-000000000001/copilot-summary",
        headers={"X-CSRF-Token": csrf_token},
        json={"force_regenerate": False},
    )
    assert resp.status_code == 503
    body = resp.json()
    assert body["error"]["code"] == "COPILOT_UNAVAILABLE"
    # Ollama URL and internal paths must not appear in the response
    assert "11434" not in resp.text
    assert "host.docker.internal" not in resp.text
    assert "ollama_url" not in resp.text


def test_copilot_provider_failure_returns_safe_503(
    client: TestClient, app_schema: None, monkeypatch: Any
) -> None:
    """Provider RuntimeError must surface as 503 without Ollama URL or stack trace."""
    from app.core.config import get_settings

    _owner_id, organization_id = register_owner(
        client,
        email="owner@copilot-fail.example.com",
        slug="copilot-fail",
    )
    operator_id = add_staff_user(
        organization_id,
        email="operator@copilot-fail.example.com",
        role=UserRole.OPERATOR,
    )
    credential, camera_id, zone_id = _pair_camera_and_zone(client)
    _ = _create_rule(client, recipient_id=operator_id, camera_ids=[camera_id], zone_ids=[zone_id])
    event_id = _ingest_event(client, credential=credential, camera_id=camera_id, zone_id=zone_id)

    # Make settings report copilot_enabled=True but provider always raises
    settings = get_settings()
    monkeypatch.setattr(settings, "copilot_enabled", True)
    monkeypatch.setattr("app.api.routes.events.get_settings", lambda: settings)

    def failing_provider_init(self: Any, settings: Any, provider: Any = None) -> None:
        self.settings = settings

        class FailingProvider:
            def generate_summary(self: Any, event_type: str, payload: Any) -> str:
                raise RuntimeError("Ollama provider is currently unavailable.")

        self.provider = FailingProvider()

    monkeypatch.setattr(CopilotService, "__init__", failing_provider_init)

    login_resp = client.post(
        "/api/v1/auth/login",
        json={"email": "operator@copilot-fail.example.com", "password": "Password1"},
    )
    csrf_token = login_resp.json()["data"]["csrf_token"]

    resp = client.post(
        f"/api/v1/events/{event_id}/copilot-summary",
        headers={"X-CSRF-Token": csrf_token},
        json={"force_regenerate": False},
    )
    assert resp.status_code == 503
    body = resp.json()
    assert body["error"]["code"] == "COPILOT_UNAVAILABLE"
    # Confirm no Ollama URL, host, or Python traceback exposed
    assert "11434" not in resp.text
    assert "host.docker.internal" not in resp.text
    assert "Traceback" not in resp.text
    assert "RuntimeError" not in resp.text
