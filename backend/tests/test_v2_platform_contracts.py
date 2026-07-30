from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from pydantic import ValidationError
from sqlalchemy import inspect
from sqlalchemy.orm import Session

from app.api.schemas.v2_common import V2EffectivePermissions, V2Failure, V2ListQuery
from app.api.schemas.v2_hierarchy import AreaCreateRequest, BuildingCreateRequest
from app.api.schemas.v2_investigation import (
    IncidentEvidenceCreateRequest,
    MonitoringAgentAssignmentRequest,
    MonitoringAgentCreateRequest,
    MonitoringAgentDeploymentCreateRequest,
    MonitoringAgentDeploymentResponse,
    MonitoringAgentVersionCreateRequest,
    SearchJobCreateRequest,
    SearchResultResponse,
)
from app.api.schemas.v2_recording import (
    ClipCreateRequest,
    ClipExportJobCreateRequest,
    ClipExportJobResponse,
    ClipShareCreateRequest,
    RecordingPolicyCreateRequest,
    TimelineAvailabilityQuery,
)
from app.api.schemas.v2_runtime import RuntimeTelemetryIngestRequest, RuntimeTelemetryItem
from app.db import Base
from app.db.models import (
    Area,
    Building,
    Clip,
    ClipExportJob,
    ClipShareLink,
    Floor,
    Incident,
    IncidentEvidence,
    MonitoringAgent,
    MonitoringAgentAssignment,
    MonitoringAgentDeployment,
    MonitoringAgentVersion,
    RecordingPolicy,
    RecordingSegment,
    RuntimeTelemetrySample,
    SearchJob,
    SearchResult,
)

V2_TENANT_MODELS = (
    Area,
    Building,
    Clip,
    ClipExportJob,
    ClipShareLink,
    Floor,
    Incident,
    IncidentEvidence,
    MonitoringAgent,
    MonitoringAgentAssignment,
    MonitoringAgentDeployment,
    MonitoringAgentVersion,
    RecordingPolicy,
    RecordingSegment,
    RuntimeTelemetrySample,
    SearchJob,
    SearchResult,
)


def test_openapi_examples_are_attached_to_contract_schemas() -> None:
    for schema in (
        BuildingCreateRequest,
        RecordingPolicyCreateRequest,
        SearchJobCreateRequest,
        RuntimeTelemetryItem,
    ):
        assert schema.model_json_schema().get("examples"), schema.__name__


def test_every_v2_contract_table_is_tenant_scoped() -> None:
    for model in V2_TENANT_MODELS:
        columns = {column.name for column in inspect(model).columns}
        assert "organization_id" in columns, model.__tablename__
        assert "id" in columns, model.__tablename__


def test_contract_requests_never_accept_client_organization_context() -> None:
    now = datetime.now(UTC)
    with pytest.raises(ValidationError):
        RuntimeTelemetryIngestRequest.model_validate(
            {
                "organization_id": str(uuid.uuid4()),
                "samples": [
                    {
                        "sampled_at": now,
                        "provider": "openvino",
                    }
                ],
            }
        )


@pytest.mark.parametrize(
    "unsafe_key",
    ["rtsp_url", "cameraPassword", "face_embedding", "licensePlate", "rawTensor", "access_token"],
)
def test_agent_contract_rejects_sensitive_or_identity_configuration(unsafe_key: str) -> None:
    with pytest.raises(ValidationError):
        MonitoringAgentVersionCreateRequest.model_validate(
            {
                "capability": "line_crossing",
                "rule_config": {unsafe_key: "not-accepted"},
                "provider_requirements": {},
            }
        )


def test_agent_contract_rejects_nested_unsafe_configuration() -> None:
    with pytest.raises(ValidationError):
        MonitoringAgentVersionCreateRequest.model_validate(
            {
                "capability": "vehicle_counting",
                "rule_config": {
                    "detector": {
                        "endpoint": {"camera_credentials": "must-never-enter-the-control-plane"}
                    }
                },
                "provider_requirements": {},
            }
        )


def test_search_contract_is_structured_bounded_and_identity_free() -> None:
    now = datetime.now(UTC)
    valid = SearchJobCreateRequest.model_validate(
        {
            "query_text": "vehicles entering the north gate",
            "filters": {
                "from_time": now - timedelta(hours=2),
                "to_time": now,
                "object_classes": ["car", "bus"],
                "directions": ["entry"],
            },
        }
    )
    assert valid.filters.object_classes == ["car", "bus"]

    with pytest.raises(ValidationError):
        SearchJobCreateRequest.model_validate(
            {
                "filters": {
                    "from_time": now - timedelta(hours=2),
                    "to_time": now,
                    "face": "someone",
                }
            }
        )


def test_scope_and_evidence_contracts_require_explicit_references() -> None:
    with pytest.raises(ValidationError):
        MonitoringAgentAssignmentRequest.model_validate({})
    with pytest.raises(ValidationError):
        MonitoringAgentAssignmentRequest.model_validate(
            {"site_id": str(uuid.uuid4()), "camera_id": str(uuid.uuid4())}
        )
    with pytest.raises(ValidationError):
        IncidentEvidenceCreateRequest.model_validate({"evidence_type": "event"})


def test_recording_and_clip_contracts_bound_scope_and_duration() -> None:
    now = datetime.now(UTC)
    with pytest.raises(ValidationError):
        RecordingPolicyCreateRequest.model_validate(
            {
                "name": "invalid",
                "site_id": str(uuid.uuid4()),
                "camera_id": str(uuid.uuid4()),
                "retention_days": 30,
            }
        )
    with pytest.raises(ValidationError):
        ClipCreateRequest.model_validate(
            {
                "camera_id": str(uuid.uuid4()),
                "started_at": now,
                "ended_at": now + timedelta(hours=2),
            }
        )


def test_area_floor_requires_building() -> None:
    with pytest.raises(ValidationError):
        AreaCreateRequest.model_validate(
            {
                "floor_id": str(uuid.uuid4()),
                "name": "Corridor",
            }
        )


def test_v2_models_are_registered_in_metadata(db_session: Session) -> None:
    expected = {model.__tablename__ for model in V2_TENANT_MODELS}
    assert expected <= set(Base.metadata.tables)
    assert db_session.bind is not None
    assert expected <= set(inspect(db_session.bind).get_table_names())


def test_v2_list_query_matches_existing_cursor_pagination_bounds() -> None:
    assert V2ListQuery().limit == 50
    assert V2ListQuery(limit=100, cursor="abc_DEF-123").cursor == "abc_DEF-123"
    with pytest.raises(ValidationError):
        V2ListQuery(limit=101)
    with pytest.raises(ValidationError):
        V2ListQuery(cursor="not a cursor")


def test_effective_permissions_and_failures_are_bounded_and_privacy_safe() -> None:
    permissions = V2EffectivePermissions.model_validate(
        {
            "role": "operator",
            "can_view_live": True,
            "can_view_recordings": True,
            "can_export_clips": True,
            "can_share_clips": False,
            "can_search": True,
            "can_manage_monitoring_agents": False,
            "can_manage_incidents": True,
            "can_view_runtime_telemetry": False,
        }
    )
    assert permissions.can_export_clips is True

    with pytest.raises(ValidationError):
        V2Failure.model_validate(
            {
                "failure_code": "edge_offline",
                "message": "retry later",
                "retryable": True,
                "failed_at": datetime.now(UTC),
                "details": {"rtsp_url": "must-not-leave-the-edge"},
            }
        )


def test_timeline_availability_query_is_timezone_aware_and_bounded() -> None:
    now = datetime.now(UTC)
    valid = TimelineAvailabilityQuery.model_validate(
        {
            "camera_id": str(uuid.uuid4()),
            "from_time": now - timedelta(hours=6),
            "to_time": now,
        }
    )
    assert valid.max_intervals == 500

    with pytest.raises(ValidationError):
        TimelineAvailabilityQuery.model_validate(
            {
                "camera_id": str(uuid.uuid4()),
                "from_time": now - timedelta(days=32),
                "to_time": now,
            }
        )
    with pytest.raises(ValidationError):
        TimelineAvailabilityQuery.model_validate(
            {
                "camera_id": str(uuid.uuid4()),
                "from_time": datetime(2026, 7, 29, 10, 0),
                "to_time": datetime(2026, 7, 29, 11, 0),
            }
        )


def test_clip_share_expiry_must_be_future() -> None:
    with pytest.raises(ValidationError):
        ClipShareCreateRequest.model_validate(
            {
                "expires_at": datetime.now(UTC) - timedelta(seconds=1),
                "max_views": 1,
            }
        )


def test_clip_export_request_is_bounded_and_server_owns_tenant_context() -> None:
    now = datetime.now(UTC)
    payload = {
        "camera_id": str(uuid.uuid4()),
        "idempotency_key": "export-request-0001",
        "started_at": now - timedelta(seconds=30),
        "ended_at": now,
    }
    assert (
        ClipExportJobCreateRequest.model_validate(payload).idempotency_key == "export-request-0001"
    )
    with pytest.raises(ValidationError):
        ClipExportJobCreateRequest.model_validate(payload | {"organization_id": str(uuid.uuid4())})
    with pytest.raises(ValidationError):
        ClipExportJobCreateRequest.model_validate(payload | {"edge_device_id": str(uuid.uuid4())})


def test_clip_export_response_enforces_failure_lifecycle() -> None:
    now = datetime.now(UTC)
    payload = {
        "id": uuid.uuid4(),
        "organization_id": uuid.uuid4(),
        "site_id": uuid.uuid4(),
        "edge_device_id": uuid.uuid4(),
        "camera_id": uuid.uuid4(),
        "requested_by_user_id": uuid.uuid4(),
        "idempotency_key": "export-request-0002",
        "title": None,
        "started_at": now - timedelta(seconds=30),
        "ended_at": now,
        "status": "failed",
        "output_clip_id": None,
        "output_clip": None,
        "failure_code": "edge_offline",
        "processing_started_at": now - timedelta(seconds=2),
        "completed_at": None,
        "failed_at": now,
        "cancelled_at": None,
        "expires_at": now + timedelta(days=1),
        "created_at": now - timedelta(seconds=3),
        "updated_at": now,
    }
    assert ClipExportJobResponse.model_validate(payload).status == "failed"
    with pytest.raises(ValidationError):
        ClipExportJobResponse.model_validate(payload | {"failure_code": None})


@pytest.mark.parametrize(
    "intent",
    [
        "recognize a face",
        "match a license plate",
        "track a number plate",
        "detect a fight",
        "detect fire or smoke",
        "detect a fall",
        "detect a weapon",
        "check PPE helmets",
    ],
)
def test_monitoring_agent_rejects_private_or_unvalidated_intents(intent: str) -> None:
    with pytest.raises(ValidationError):
        MonitoringAgentCreateRequest.model_validate({"name": "Unsafe agent", "intent": intent})


def test_monitoring_agent_capability_is_allowlisted_and_config_is_edge_safe() -> None:
    with pytest.raises(ValidationError):
        MonitoringAgentVersionCreateRequest.model_validate(
            {
                "capability": "fight_detection",
                "rule_config": {},
                "provider_requirements": {},
            }
        )
    with pytest.raises(ValidationError):
        MonitoringAgentVersionCreateRequest.model_validate(
            {
                "capability": "line_crossing",
                "rule_config": {"source": "rtsp://private-camera/live"},
                "provider_requirements": {},
            }
        )


def test_search_query_rejects_private_stream_or_identity_content() -> None:
    now = datetime.now(UTC)
    for query in ("find this face", "inspect rtsp://camera/live", "match license plate"):
        with pytest.raises(ValidationError):
            SearchJobCreateRequest.model_validate(
                {
                    "query_text": query,
                    "filters": {"from_time": now - timedelta(hours=1), "to_time": now},
                }
            )


def test_search_result_reference_must_match_kind_exactly() -> None:
    now = datetime.now(UTC)
    payload = {
        "id": uuid.uuid4(),
        "organization_id": uuid.uuid4(),
        "search_job_id": uuid.uuid4(),
        "camera_id": uuid.uuid4(),
        "event_id": uuid.uuid4(),
        "clip_id": None,
        "recording_segment_id": None,
        "evidence_kind": "event",
        "occurred_at": now,
        "rank": 1,
        "model_score": 0.8,
        "match_summary": {"object_class": "car"},
        "created_at": now,
        "updated_at": now,
    }
    assert SearchResultResponse.model_validate(payload).evidence_kind == "event"
    with pytest.raises(ValidationError):
        SearchResultResponse.model_validate(
            payload | {"evidence_kind": "clip", "clip_id": uuid.uuid4()}
        )


def test_incident_evidence_reference_must_match_type_exactly() -> None:
    event_id = uuid.uuid4()
    event_media_id = uuid.uuid4()
    assert (
        IncidentEvidenceCreateRequest.model_validate(
            {"evidence_type": "event", "event_id": event_id}
        ).event_id
        == event_id
    )
    assert (
        IncidentEvidenceCreateRequest.model_validate(
            {"evidence_type": "snapshot", "event_media_id": event_media_id}
        ).event_media_id
        == event_media_id
    )
    with pytest.raises(ValidationError):
        IncidentEvidenceCreateRequest.model_validate(
            {
                "evidence_type": "event",
                "event_id": event_id,
                "clip_id": uuid.uuid4(),
            }
        )
    with pytest.raises(ValidationError):
        IncidentEvidenceCreateRequest.model_validate(
            {"evidence_type": "snapshot", "event_id": event_id}
        )


def test_monitoring_deployment_requires_concrete_target_and_valid_sha() -> None:
    request = MonitoringAgentDeploymentCreateRequest.model_validate(
        {
            "agent_version_id": uuid.uuid4(),
            "edge_device_id": uuid.uuid4(),
            "camera_id": uuid.uuid4(),
            "config_sha256": "A" * 64,
        }
    )
    assert request.config_sha256 == "a" * 64
    with pytest.raises(ValidationError):
        MonitoringAgentDeploymentCreateRequest.model_validate(
            {
                "agent_version_id": uuid.uuid4(),
                "edge_device_id": uuid.uuid4(),
                "camera_id": uuid.uuid4(),
                "config_sha256": "not-a-sha",
            }
        )


def test_monitoring_deployment_response_enforces_lifecycle() -> None:
    now = datetime.now(UTC)
    payload = {
        "id": uuid.uuid4(),
        "organization_id": uuid.uuid4(),
        "site_id": uuid.uuid4(),
        "edge_device_id": uuid.uuid4(),
        "camera_id": uuid.uuid4(),
        "agent_version_id": uuid.uuid4(),
        "deployed_by_user_id": uuid.uuid4(),
        "config_sha256": "a" * 64,
        "status": "active",
        "failure_code": None,
        "deployment_started_at": now - timedelta(seconds=5),
        "activated_at": now,
        "failed_at": None,
        "deactivated_at": None,
        "created_at": now - timedelta(seconds=10),
        "updated_at": now,
    }
    assert MonitoringAgentDeploymentResponse.model_validate(payload).status == "active"
    with pytest.raises(ValidationError):
        MonitoringAgentDeploymentResponse.model_validate(payload | {"activated_at": None})


def test_gate1_completion_model_columns_and_constraints_are_registered() -> None:
    hierarchy_columns = {
        model.__tablename__: {column.name: column for column in inspect(model).columns}
        for model in (Building, Floor, Area)
    }
    assert all(columns["created_by_user_id"].nullable for columns in hierarchy_columns.values())

    export_columns = {column.name for column in inspect(ClipExportJob).columns}
    deployment_columns = {column.name for column in inspect(MonitoringAgentDeployment).columns}
    assert {
        "organization_id",
        "site_id",
        "edge_device_id",
        "camera_id",
        "requested_by_user_id",
        "idempotency_key",
        "failure_code",
        "output_clip_id",
    } <= export_columns
    assert {
        "organization_id",
        "site_id",
        "edge_device_id",
        "camera_id",
        "deployed_by_user_id",
        "config_sha256",
        "failure_code",
    } <= deployment_columns
    assert "event_media_id" in {column.name for column in inspect(IncidentEvidence).columns}

    assert "ck_search_results_search_result_reference_matches_kind" in {
        constraint.name for constraint in SearchResult.__table__.constraints
    }
    assert "ck_incident_evidence_incident_evidence_reference_matches_type" in {
        constraint.name for constraint in IncidentEvidence.__table__.constraints
    }
    assert "ck_monitoring_agent_assignments_monitoring_agent_assignment_zone_requires_camera" in {
        constraint.name for constraint in MonitoringAgentAssignment.__table__.constraints
    }
    assert "ck_clip_share_links_clip_share_link_future_expiry" in {
        constraint.name for constraint in ClipShareLink.__table__.constraints
    }
