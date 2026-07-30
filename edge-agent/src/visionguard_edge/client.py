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


class ConfigSyncResult(BaseModel):
    model_config = ConfigDict(extra="ignore")

    config_revision: int = Field(ge=0)
    organization_id: str | None = None
    edge_device_id: str | None = None
    unchanged: bool = False
    server_time: str
    cameras: list[dict[str, Any]] = Field(default_factory=list)


class HealthReportResult(BaseModel):
    model_config = ConfigDict(extra="ignore")

    accepted_count: int = Field(ge=0)
    rejected_count: int = Field(ge=0)
    results: list[dict[str, Any]] = Field(default_factory=list)


class EventIngestResult(BaseModel):
    model_config = ConfigDict(extra="ignore")

    ingestion_status: str
    event: dict[str, Any]


class MediaUploadResult(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: str
    media_type: str
    content_type: str
    expected_size_bytes: int
    upload_url: str
    upload_expires_at: str


class MediaCompleteResult(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: str
    upload_status: str


class MetricsIngestResult(BaseModel):
    model_config = ConfigDict(extra="ignore")

    accepted_count: int = Field(ge=0)
    duplicate_count: int = Field(ge=0)
    rejected_count: int = Field(ge=0)
    results: list[dict[str, Any]] = Field(default_factory=list)


class RecordingSegmentsResult(BaseModel):
    model_config = ConfigDict(extra="ignore")

    accepted_count: int = Field(ge=0)
    duplicate_count: int = Field(ge=0)
    results: list[dict[str, Any]] = Field(default_factory=list)


class EdgeMediaJobItem(BaseModel):
    model_config = ConfigDict(extra="ignore")

    job_id: str
    job_type: str
    camera_id: str
    site_id: str
    started_at: str
    ended_at: str
    package_format: str
    source_segments: list[dict[str, Any]] = Field(default_factory=list)
    upload_url: str
    upload_headers: dict[str, str] = Field(default_factory=dict)
    storage_key: str
    content_type: str
    width: int | None = None
    height: int | None = None


class EdgeMediaJobBatchResult(BaseModel):
    model_config = ConfigDict(extra="ignore")

    jobs: list[EdgeMediaJobItem] = Field(default_factory=list)


class ModelPerformanceResult(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: str
    source_report_id: str
    model_id: str
    assignment_id: str | None = None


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
        queue_depth: int = 0,
        health_status: str = "healthy",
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
                "queue_depth": queue_depth,
                "health_status": health_status,
            },
        )
        try:
            return HeartbeatResult.model_validate(payload["data"])
        except (KeyError, ValidationError) as exc:
            raise EdgeRequestError("The heartbeat response was invalid.") from exc

    def fetch_config(
        self,
        identity: DeviceIdentity,
        *,
        since_version: int | None = None,
    ) -> ConfigSyncResult:
        path = "/edge/config"
        if since_version is not None:
            path = f"{path}?since_version={since_version}"
        payload = self._request("GET", path, identity=identity)
        try:
            return ConfigSyncResult.model_validate(payload["data"])
        except (KeyError, ValidationError) as exc:
            raise EdgeRequestError("The configuration response was invalid.") from exc

    def submit_camera_health(
        self,
        identity: DeviceIdentity,
        *,
        reports: list[dict[str, Any]],
    ) -> HealthReportResult:
        payload = self._request(
            "POST",
            "/edge/cameras/health",
            identity=identity,
            json={"reports": reports},
        )
        try:
            return HealthReportResult.model_validate(payload["data"])
        except (KeyError, ValidationError) as exc:
            raise EdgeRequestError("The camera health response was invalid.") from exc

    def ingest_event(
        self,
        identity: DeviceIdentity,
        *,
        payload: dict[str, Any],
    ) -> EventIngestResult:
        response = self._request("POST", "/edge/events", identity=identity, json=payload)
        try:
            return EventIngestResult.model_validate(response["data"])
        except (KeyError, ValidationError) as exc:
            raise EdgeRequestError("The event ingestion response was invalid.") from exc

    def ingest_demo_event(
        self,
        identity: DeviceIdentity,
        *,
        demo_session_id: str,
        payload: dict[str, Any],
    ) -> EventIngestResult:
        response = self._request(
            "POST",
            f"/edge/demo-sessions/{demo_session_id}/events",
            identity=identity,
            json=payload,
        )
        try:
            return EventIngestResult.model_validate(response["data"])
        except (KeyError, ValidationError) as exc:
            raise EdgeRequestError("The Demo event ingestion response was invalid.") from exc

    def create_media_upload(
        self,
        identity: DeviceIdentity,
        *,
        event_id: str,
        media_type: str,
        content_type: str,
        expected_size_bytes: int,
    ) -> MediaUploadResult:
        response = self._request(
            "POST",
            f"/edge/events/{event_id}/media/uploads",
            identity=identity,
            json={
                "media_type": media_type,
                "content_type": content_type,
                "expected_size_bytes": expected_size_bytes,
            },
        )
        try:
            return MediaUploadResult.model_validate(response["data"])
        except (KeyError, ValidationError) as exc:
            raise EdgeRequestError("The media upload response was invalid.") from exc

    def complete_media_upload(
        self,
        identity: DeviceIdentity,
        *,
        event_id: str,
        media_id: str,
        checksum: str | None = None,
    ) -> MediaCompleteResult:
        response = self._request(
            "POST",
            f"/edge/events/{event_id}/media/{media_id}/complete",
            identity=identity,
            json={"checksum": checksum},
        )
        try:
            return MediaCompleteResult.model_validate(response["data"])
        except (KeyError, ValidationError) as exc:
            raise EdgeRequestError("The media completion response was invalid.") from exc

    def submit_recording_segments(
        self,
        identity: DeviceIdentity,
        *,
        segments: list[dict[str, object]],
    ) -> RecordingSegmentsResult:
        response = self._request(
            "POST",
            "/edge/recording-segments",
            identity=identity,
            json={"segments": segments},
        )
        try:
            return RecordingSegmentsResult.model_validate(response["data"])
        except (KeyError, ValidationError) as exc:
            raise EdgeRequestError("The recording metadata response was invalid.") from exc

    def list_recording_media_jobs(
        self,
        identity: DeviceIdentity,
        *,
        limit: int = 10,
    ) -> EdgeMediaJobBatchResult:
        response = self._request(
            "GET",
            f"/edge/recording-media-jobs?limit={limit}",
            identity=identity,
        )
        try:
            return EdgeMediaJobBatchResult.model_validate(response["data"])
        except (KeyError, ValidationError) as exc:
            raise EdgeRequestError("The recording media job response was invalid.") from exc

    def update_recording_media_job_state(
        self,
        identity: DeviceIdentity,
        *,
        job_id: str,
        status: str,
        failure_code: str | None = None,
    ) -> dict[str, Any]:
        return self._request(
            "POST",
            f"/edge/recording-media-jobs/{job_id}/state",
            identity=identity,
            json={"status": status, "failure_code": failure_code},
        )

    def complete_recording_media_job(
        self,
        identity: DeviceIdentity,
        *,
        job_id: str,
        content_type: str,
        size_bytes: int,
        checksum_sha256: str,
    ) -> dict[str, Any]:
        return self._request(
            "POST",
            f"/edge/recording-media-jobs/{job_id}/complete",
            identity=identity,
            json={
                "content_type": content_type,
                "size_bytes": size_bytes,
                "checksum_sha256": checksum_sha256,
            },
        )

    def submit_metrics(
        self,
        identity: DeviceIdentity,
        *,
        metrics: list[dict[str, Any]],
    ) -> MetricsIngestResult:
        response = self._request(
            "POST",
            "/edge/metrics",
            identity=identity,
            json={"metrics": metrics},
        )
        try:
            return MetricsIngestResult.model_validate(response["data"])
        except (KeyError, ValidationError) as exc:
            raise EdgeRequestError("The metrics ingestion response was invalid.") from exc

    def submit_model_performance(
        self,
        identity: DeviceIdentity,
        *,
        report: dict[str, Any],
    ) -> ModelPerformanceResult:
        response = self._request(
            "POST",
            "/edge/model-performance",
            identity=identity,
            json=report,
        )
        try:
            return ModelPerformanceResult.model_validate(response["data"])
        except (KeyError, ValidationError) as exc:
            raise EdgeRequestError("The model performance response was invalid.") from exc

    def upload_media_file(
        self,
        *,
        upload_url: str,
        file_path: str,
        content_type: str,
        extra_headers: dict[str, str] | None = None,
    ) -> None:
        try:
            with open(file_path, "rb") as handle:
                with httpx.Client(timeout=self.timeout_seconds, transport=self.transport) as client:
                    response = client.put(
                        upload_url,
                        content=handle,
                        headers={"Content-Type": content_type, **(extra_headers or {})},
                    )
        except (OSError, httpx.TransportError) as exc:
            raise EdgeTemporaryError("Event media could not be uploaded.") from exc
        if response.status_code in {408, 429} or response.status_code >= 500:
            raise EdgeTemporaryError("Event media storage is temporarily unavailable.")
        if response.is_error:
            raise EdgeRequestError("Event media storage rejected the upload.")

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
            error_data = payload.get("error", {})
            message = error_data.get("message")
            details = error_data.get("details")
            if isinstance(message, str) and message:
                if details:
                    return f"{message} Details: {details}"
                return message
        except (ValueError, AttributeError):
            pass
        return f"The VisionGuard backend rejected the request ({response.status_code})."
