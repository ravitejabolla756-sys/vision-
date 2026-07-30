from __future__ import annotations

from app.api.schemas.v2_common import V2EffectivePermissions, V2Failure, V2ListQuery
from app.api.schemas.v2_investigation import (
    MonitoringAgentDeploymentCreateRequest,
    MonitoringAgentVersionCreateRequest,
    SearchJobCreateRequest,
)
from app.api.schemas.v2_recording import (
    ClipExportJobCreateRequest,
    EvidenceArchiveCreateRequest,
    PlaybackJobCreateRequest,
    PlaybackJobResponse,
    ThumbnailRequest,
    TimelineAvailabilityQuery,
    TimelineAvailabilityResponse,
)
from app.main import app


def test_v2_contract_schemas_generate_openapi_compatible_examples() -> None:
    schemas = (
        V2ListQuery,
        V2EffectivePermissions,
        V2Failure,
        TimelineAvailabilityQuery,
        TimelineAvailabilityResponse,
        PlaybackJobCreateRequest,
        PlaybackJobResponse,
        ThumbnailRequest,
        EvidenceArchiveCreateRequest,
        ClipExportJobCreateRequest,
        SearchJobCreateRequest,
        MonitoringAgentVersionCreateRequest,
        MonitoringAgentDeploymentCreateRequest,
    )
    for schema in schemas:
        generated = schema.model_json_schema(mode="validation")
        assert generated["type"] == "object", schema.__name__
        assert generated.get("examples"), schema.__name__


def test_live_application_openapi_exposes_only_accepted_operational_routes() -> None:
    document = app.openapi()
    assert document["openapi"].startswith("3.")
    assert "/api/v1/cameras" in document["paths"]
    assert "/api/v1/events" in document["paths"]

    still_reserved_paths = {
        "/api/v1/recording-policies",
        "/api/v1/clips/{clip_id}/export-jobs",
        "/api/v1/search-jobs",
        "/api/v1/monitoring-agents",
        "/api/v1/incidents",
        "/api/v1/edge/runtime-telemetry",
    }
    assert still_reserved_paths.isdisjoint(document["paths"])

    gate2b_paths = {
        "/api/v1/cameras/{camera_id}/timeline-availability",
        "/api/v1/cameras/{camera_id}/playback-jobs",
        "/api/v1/playback-jobs/{job_id}",
        "/api/v1/recording-thumbnails",
        "/api/v1/evidence-archives",
        "/api/v1/edge/recording-media-jobs",
        "/api/v1/edge/recording-media-jobs/{job_id}/state",
        "/api/v1/edge/recording-media-jobs/{job_id}/complete",
    }
    assert gate2b_paths <= set(document["paths"])


def test_v2_create_contracts_do_not_accept_server_derived_tenant_or_actor_fields() -> None:
    for schema in (
        ClipExportJobCreateRequest,
        PlaybackJobCreateRequest,
        ThumbnailRequest,
        EvidenceArchiveCreateRequest,
        SearchJobCreateRequest,
        MonitoringAgentDeploymentCreateRequest,
    ):
        properties = schema.model_json_schema()["properties"]
        assert "organization_id" not in properties
        assert "requested_by_user_id" not in properties
        assert "deployed_by_user_id" not in properties
