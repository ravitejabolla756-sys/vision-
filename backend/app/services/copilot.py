from __future__ import annotations

import json
import logging
import urllib.error
import urllib.request
import uuid
from typing import Any, Literal, Protocol

from pydantic import BaseModel, Field, field_validator
from sqlalchemy.orm import Session

from app.api.errors import ApiError
from app.core.config import Settings
from app.db.models import Event
from app.services.audit import AuditService

logger = logging.getLogger(__name__)


class CopilotResponse(BaseModel):
    summary: str = Field(..., min_length=1, max_length=1000)
    severity: Literal["informational", "low", "medium", "high", "critical"]
    requires_human_review: bool
    recommended_actions: list[str] = Field(..., min_length=1, max_length=10)
    trigger_explanation: list[str] = Field(..., min_length=1, max_length=10)
    limitations: list[str] = Field(..., min_length=1, max_length=10)
    confidence_note: str = Field(..., min_length=1, max_length=1000)

    model_config = {"extra": "forbid"}

    @field_validator("requires_human_review")
    @classmethod
    def force_human_review(cls, v: bool) -> bool:
        # safety reviews must always require human verification
        return True


class CopilotProvider(Protocol):
    def generate_summary(self, event_type: str, payload: dict[str, Any]) -> str: ...


class OllamaCopilotProvider(CopilotProvider):
    def __init__(self, ollama_url: str, model_name: str, timeout_seconds: float = 10.0) -> None:
        self.ollama_url = ollama_url
        self.model_name = model_name
        self.timeout_seconds = timeout_seconds

    def generate_summary(self, event_type: str, payload: dict[str, Any]) -> str:
        system_prompt = (
            "You are the Vision OS Safety Copilot.\n"
            "Your job is to generate a structured analysis of a safety/security event "
            "based strictly on the provided facts.\n"
            "Safety Rules:\n"
            "- Use only the supplied sanitized event facts.\n"
            "- Do not invent missing information.\n"
            "- Do not identify individuals.\n"
            "- Do not interpret detector confidence as calibrated probability or "
            "guaranteed accuracy.\n"
            "- Report detector confidence only as a model-generated score.\n"
            "- Always require human verification.\n"
            "- Do not recommend weakening or automatically changing safety thresholds.\n"
            "- Do not trigger, suppress, acknowledge, resolve, or mark events as "
            "false-positive.\n"
            "- Do not contact emergency services.\n"
            "- Do not delay existing alerts.\n"
            "- Do not expose internal reasoning.\n"
            "- Return only the required structured JSON object.\n"
            "Confidence Wording Rule:\n"
            "When describing detector confidence, you MUST use wording equivalent to:\n"
            "'The local detector reported confidence <score>. This is a model-specific "
            "score and does not guarantee real-world accuracy.'\n"
            "Where <score> is the exact detector_confidence value from the payload "
            "(never invent or change this value).\n"
        )

        user_prompt = f"Event facts:\n{json.dumps(payload, indent=2)}"

        request_body = {
            "model": self.model_name,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "stream": False,
            # Disable chain-of-thought / thinking mode explicitly.
            # qwen3 reports "thinking" as a capability; without this the model
            # may embed <think>...</think> blocks in content or populate the
            # separate message.thinking field.  We never read, store, log, or
            # return the thinking field – but suppressing it at the request
            # level is the first line of defence.
            "think": False,
            "options": {"temperature": 0},
            "format": {
                "type": "object",
                "properties": {
                    "summary": {"type": "string"},
                    "severity": {
                        "type": "string",
                        "enum": ["informational", "low", "medium", "high", "critical"],
                    },
                    "requires_human_review": {"type": "boolean"},
                    "recommended_actions": {"type": "array", "items": {"type": "string"}},
                    "trigger_explanation": {"type": "array", "items": {"type": "string"}},
                    "limitations": {"type": "array", "items": {"type": "string"}},
                    "confidence_note": {"type": "string"},
                },
                "required": [
                    "summary",
                    "severity",
                    "requires_human_review",
                    "recommended_actions",
                    "trigger_explanation",
                    "limitations",
                    "confidence_note",
                ],
                "additionalProperties": False,
            },
        }

        url = f"{self.ollama_url.rstrip('/')}/api/chat"
        data_bytes = json.dumps(request_body).encode("utf-8")

        # Impose bounds on request size (max 64KB to prevent payload injection)
        if len(data_bytes) > 65536:
            raise ValueError("Ollama request payload exceeds size limits.")

        try:
            req = urllib.request.Request(
                url, data=data_bytes, headers={"Content-Type": "application/json"}, method="POST"
            )
            with urllib.request.urlopen(req, timeout=self.timeout_seconds) as response:
                res_body = response.read().decode("utf-8")
                res_data = json.loads(res_body)
                # Only read message.content – never access message.thinking
                content = res_data.get("message", {}).get("content", "")
                return str(content)
        except urllib.error.URLError as exc:
            logger.error(f"Ollama API request failed: {str(exc)}")
            raise RuntimeError("Ollama provider is currently unavailable.") from exc
        except Exception as exc:
            logger.error(f"Ollama execution error: {str(exc)}")
            raise RuntimeError("Ollama provider failed to execute.") from exc


class FakeCopilotProvider(CopilotProvider):
    def __init__(self, response_json: dict[str, Any] | None = None) -> None:
        self.response_json = response_json or {
            "summary": "Mock summary of crowd event.",
            "severity": "medium",
            "requires_human_review": True,
            "recommended_actions": ["Verify camera view", "Alert security team"],
            "trigger_explanation": ["Crowd count exceeded threshold of 5 people"],
            "limitations": ["Camera resolution limits detail"],
            "confidence_note": (
                "The local detector reported confidence 0.88. This is a model-specific "
                "score and does not guarantee real-world accuracy."
            ),
        }

    def generate_summary(self, event_type: str, payload: dict[str, Any]) -> str:
        resp = dict(self.response_json)
        conf = payload.get("detector_confidence", 0.88)
        resp["confidence_note"] = (
            f"The local detector reported confidence {conf}. This is a model-specific "
            "score and does not guarantee real-world accuracy."
        )
        return json.dumps(resp)


class CopilotService:
    def __init__(self, settings: Settings, provider: CopilotProvider | None = None) -> None:
        self.settings = settings
        self.provider = provider or OllamaCopilotProvider(
            ollama_url=settings.ollama_url,
            model_name=settings.ollama_model,
            timeout_seconds=settings.ollama_timeout_seconds,
        )

    def generate_event_summary(
        self,
        session: Session,
        *,
        event_id: uuid.UUID,
        organization_id: uuid.UUID,
        user_id: uuid.UUID,
        force_regenerate: bool = False,
    ) -> CopilotResponse:
        # 1. Tenant Isolation & Event Ownership Validation
        event = session.get(Event, event_id)
        if event is None or event.organization_id != organization_id:
            raise ApiError(status_code=404, code="EVENT_NOT_FOUND", message="Event was not found.")

        # 2. Caching check
        metadata = event.event_metadata or {}
        if not force_regenerate and "copilot_summary" in metadata:
            cached_data = metadata["copilot_summary"]
            try:
                return CopilotResponse.model_validate(cached_data)
            except Exception:
                # If cached summary is corrupted/stale, re-generate it
                pass

        # 3. Sanitization (Strict Allowlist)
        payload = {
            "event_type": event.event_type.value,
            "camera_name": event.camera.name if event.camera else "Unknown Camera",
            "zone_name": event.zone.name if event.zone else "Unknown Zone",
            "occurred_at": event.occurred_at.isoformat() if event.occurred_at else None,
            "duration_seconds": metadata.get("duration_seconds")
            if isinstance(metadata, dict)
            else None,
            "person_count": event.person_count,
            "vehicle_count": metadata.get("vehicle_count") if isinstance(metadata, dict) else None,
            "configured_threshold": metadata.get("configured_threshold")
            if isinstance(metadata, dict)
            else None,
            "detector_confidence": event.confidence,
            "anonymous_detector_signals": metadata.get("anonymous_detector_signals")
            if isinstance(metadata, dict)
            else None,
            "model_name": metadata.get("model_name") if isinstance(metadata, dict) else None,
            "model_version": metadata.get("model_version") if isinstance(metadata, dict) else None,
            "status": event.status.value,
        }

        # 4. Call Copilot Provider
        raw_response = self.provider.generate_summary(event.event_type.value, payload)

        # 5. Strict Response validations
        # Reject thinking tags
        if "<think>" in raw_response or "</think>" in raw_response:
            raise ApiError(
                status_code=502,
                code="COPILOT_INVALID_RESPONSE",
                message="Reasoning tags detected in Ollama response.",
            )

        # JSON parsing
        try:
            parsed = json.loads(raw_response)
        except json.JSONDecodeError as exc:
            raise ApiError(
                status_code=502,
                code="COPILOT_INVALID_RESPONSE",
                message="Invalid JSON returned by Ollama.",
            ) from exc

        # Pydantic validation
        try:
            response_obj = CopilotResponse.model_validate(parsed)
        except Exception as exc:
            raise ApiError(
                status_code=502,
                code="COPILOT_INVALID_RESPONSE",
                message=f"Structured schema validation failed: {str(exc)}",
            ) from exc

        # 6. Update cache in event metadata
        # Make copy to trigger SQLAlchemy mutation tracking
        meta_copy = dict(metadata)
        meta_copy["copilot_summary"] = response_obj.model_dump()
        event.event_metadata = meta_copy
        session.add(event)

        # 7. Audit Logging
        AuditService.record(
            session,
            organization_id=organization_id,
            action="generate_copilot_summary",
            entity_type="event",
            actor_type="user",
            user_id=user_id,
            entity_id=event.id,
        )

        session.commit()
        return response_obj
