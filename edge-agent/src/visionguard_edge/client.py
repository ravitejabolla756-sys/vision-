from __future__ import annotations

from dataclasses import dataclass
from typing import Any, cast

import httpx
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from visionguard_edge.identity import DeviceIdentity


class EdgeClientError(RuntimeError):
    pass


class EdgeAuthenticationError(EdgeClientError):
    pass


class EdgeRequestError(EdgeClientError):
    pass


class EdgeTemporaryError(EdgeClientError):
    pass


class PairingResult(BaseModel):
    model_config = ConfigDict(extra="ignore")

    device_id: str
    credential: str
    heartbeat_interval_seconds: int = Field(ge=10, le=3600)


class HeartbeatResult(BaseModel):
    model_config = ConfigDict(extra="ignore")

    acknowledged_at: str
    next_heartbeat_interval_seconds: int = Field(ge=10, le=3600)
    status: str


@dataclass(slots=True)
class EdgeApiClient:
    base_url: str
    timeout_seconds: float = 10.0
    transport: httpx.BaseTransport | None = None

    def pair(
        self,
        *,
        pairing_code: str,
        display_name: str,
        agent_version: str,
        platform: str,
        hostname: str,
    ) -> PairingResult:
        payload = self._request(
            "POST",
            "/edge/pair",
            json={
                "pairing_code": pairing_code,
                "display_name": display_name,
                "agent_version": agent_version,
                "platform": platform,
                "hostname": hostname,
            },
        )
        try:
            return PairingResult.model_validate(payload["data"])
        except (KeyError, ValidationError) as exc:
            raise EdgeRequestError("The pairing response was invalid.") from exc

    def me(self, identity: DeviceIdentity) -> dict[str, Any]:
        data = self._request("GET", "/edge/me", identity=identity).get("data")
        if not isinstance(data, dict):
            raise EdgeRequestError("The device identity response was invalid.")
        return cast(dict[str, Any], data)

    def heartbeat(
        self,
        identity: DeviceIdentity,
        *,
        agent_version: str,
        platform: str,
        hostname: str,
        uptime_seconds: int,
    ) -> HeartbeatResult:
        payload = self._request(
            "POST",
            "/edge/heartbeat",
            identity=identity,
            json={
                "agent_version": agent_version,
                "platform": platform,
                "hostname": hostname,
                "uptime_seconds": uptime_seconds,
                "queue_depth": 0,
                "health_status": "healthy",
            },
        )
        try:
            return HeartbeatResult.model_validate(payload["data"])
        except (KeyError, ValidationError) as exc:
            raise EdgeRequestError("The heartbeat response was invalid.") from exc

    def _request(
        self,
        method: str,
        path: str,
        *,
        identity: DeviceIdentity | None = None,
        json: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        headers = None
        if identity is not None:
            headers = {"Authorization": f"Bearer {identity.credential.get_secret_value()}"}
        try:
            with httpx.Client(
                base_url=self.base_url.rstrip("/"),
                timeout=self.timeout_seconds,
                transport=self.transport,
            ) as client:
                response = client.request(method, path, json=json, headers=headers)
        except httpx.TransportError as exc:
            raise EdgeTemporaryError("The VisionGuard backend is temporarily unavailable.") from exc

        if response.status_code in {401, 403}:
            raise EdgeAuthenticationError("The Edge device credential was rejected.")
        if response.status_code in {408, 429} or response.status_code >= 500:
            raise EdgeTemporaryError("The VisionGuard backend is temporarily unavailable.")
        if response.is_error:
            raise EdgeRequestError(self._safe_error_message(response))
        try:
            payload = response.json()
        except ValueError as exc:
            raise EdgeRequestError("The VisionGuard backend returned invalid JSON.") from exc
        if not isinstance(payload, dict):
            raise EdgeRequestError("The VisionGuard backend returned an invalid response.")
        return payload

    @staticmethod
    def _safe_error_message(response: httpx.Response) -> str:
        try:
            payload = response.json()
            message = payload.get("error", {}).get("message")
            if isinstance(message, str) and message:
                return message
        except (ValueError, AttributeError):
            pass
        return f"The VisionGuard backend rejected the request ({response.status_code})."
