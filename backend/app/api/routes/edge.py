from __future__ import annotations

import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request, status
from sqlalchemy.orm import Session

from app.api.dependencies.edge_auth import EdgeAuthContext, get_current_edge_device
from app.api.dependencies.events import get_event_service
from app.api.dependencies.metrics import get_metric_service
from app.api.errors import ApiError
from app.api.request import client_ip
from app.api.responses import success_response
from app.api.schemas.camera import (
    EdgeCameraHealthBatchRequest,
    EdgeCameraHealthBatchResponse,
    EdgeConfigResponse,
)
from app.api.schemas.common import SuccessEnvelope
from app.api.schemas.edge import (
    EdgeDeviceResponse,
    EdgeHeartbeatRequest,
    EdgeHeartbeatResponse,
    EdgePairRequest,
    EdgePairResponse,
)
from app.api.schemas.event import (
    EdgeEventIngestRequest,
    EdgeEventIngestResponse,
    EventMediaCompleteRequest,
    EventMediaResponse,
    EventMediaUploadCreateRequest,
    EventMediaUploadCreateResponse,
)
from app.api.schemas.metrics import EdgeMetricBatchRequest, EdgeMetricBatchResponse
from app.api.schemas.model_registry import PerformanceReportRequest, PerformanceReportResponse
from app.api.schemas.v2_recording import (
    ClipExportJobResponse,
    EdgeJobStateRequest,
    EdgeMediaJobBatchResponse,
    EdgeMediaJobCompleteRequest,
    EdgeRecordingSegmentBatchRequest,
    EdgeRecordingSegmentBatchResponse,
    PlaybackJobResponse,
    ThumbnailResponse,
)
from app.core.config import Settings, get_settings
from app.db.session import get_db_session
from app.services.cameras import CameraService
from app.services.edge_devices import EdgeDeviceService
from app.services.events import EventService
from app.services.metrics import MetricService
from app.services.model_performance import ModelPerformanceService
from app.services.pilot import PilotService
from app.services.recordings import RecordingPlaybackService, RecordingSegmentService
from app.services.storage import S3ObjectStorage

API_V1_PREFIX = get_settings().api_v1_prefix
router = APIRouter(prefix=f"{API_V1_PREFIX}/edge", tags=["edge"])


def get_edge_service(
    session: Annotated[Session, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> EdgeDeviceService:
    return EdgeDeviceService(session=session, settings=settings)


def get_camera_service(
    session: Annotated[Session, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> CameraService:
    return CameraService(session=session, settings=settings)


def get_recording_segment_service(
    session: Annotated[Session, Depends(get_db_session)],
) -> RecordingSegmentService:
    return RecordingSegmentService(session=session)


def get_recording_playback_service(
    session: Annotated[Session, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> RecordingPlaybackService:
    return RecordingPlaybackService(
        session=session,
        settings=settings,
        storage=S3ObjectStorage(settings=settings),
    )


def get_pilot_service(
    session: Annotated[Session, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> PilotService:
    return PilotService(session=session, settings=settings)


@router.post(
    "/pair",
    status_code=status.HTTP_201_CREATED,
    response_model=SuccessEnvelope[EdgePairResponse],
)
def pair_edge_device(
    payload: EdgePairRequest,
    request: Request,
    service: Annotated[EdgeDeviceService, Depends(get_edge_service)],
) -> dict[str, Any]:
    issued = service.pair_device(payload=payload, ip_address=client_ip(request))
    response = EdgePairResponse(
        device_id=issued.device.id,
        credential=issued.raw_credential,
        heartbeat_interval_seconds=service.settings.edge_heartbeat_interval_seconds,
        device=service.device_response(issued.device),
    )
    return success_response(response.model_dump(mode="json"))


@router.get("/me", response_model=SuccessEnvelope[EdgeDeviceResponse])
def get_edge_identity(
    edge_auth: Annotated[EdgeAuthContext, Depends(get_current_edge_device)],
    service: Annotated[EdgeDeviceService, Depends(get_edge_service)],
) -> dict[str, Any]:
    return success_response(service.device_response(edge_auth.device).model_dump(mode="json"))


@router.post("/heartbeat", response_model=SuccessEnvelope[EdgeHeartbeatResponse])
def edge_heartbeat(
    payload: EdgeHeartbeatRequest,
    request: Request,
    edge_auth: Annotated[EdgeAuthContext, Depends(get_current_edge_device)],
    service: Annotated[EdgeDeviceService, Depends(get_edge_service)],
) -> dict[str, Any]:
    acknowledged_at = service.heartbeat(
        device=edge_auth.device,
        payload=payload,
        ip_address=client_ip(request),
    )
    response = EdgeHeartbeatResponse(
        acknowledged_at=acknowledged_at,
        next_heartbeat_interval_seconds=service.settings.edge_heartbeat_interval_seconds,
        status=service.operational_status(edge_auth.device, now=acknowledged_at),
    )
    return success_response(response.model_dump(mode="json"))


@router.get("/config", response_model=SuccessEnvelope[EdgeConfigResponse])
def get_edge_config(
    edge_auth: Annotated[EdgeAuthContext, Depends(get_current_edge_device)],
    service: Annotated[CameraService, Depends(get_camera_service)],
    since_version: int | None = None,
) -> dict[str, Any]:
    response = service.edge_config(device=edge_auth.device, since_version=since_version)
    return success_response(response.model_dump(mode="json"))


@router.post(
    "/cameras/health",
    response_model=SuccessEnvelope[EdgeCameraHealthBatchResponse],
)
def post_edge_camera_health(
    payload: EdgeCameraHealthBatchRequest,
    edge_auth: Annotated[EdgeAuthContext, Depends(get_current_edge_device)],
    service: Annotated[CameraService, Depends(get_camera_service)],
) -> dict[str, Any]:
    response = service.record_edge_health(device=edge_auth.device, payload=payload)
    return success_response(response.model_dump(mode="json"))


@router.post(
    "/recording-segments",
    response_model=SuccessEnvelope[EdgeRecordingSegmentBatchResponse],
)
def ingest_recording_segments(
    payload: EdgeRecordingSegmentBatchRequest,
    edge_auth: Annotated[EdgeAuthContext, Depends(get_current_edge_device)],
    service: Annotated[RecordingSegmentService, Depends(get_recording_segment_service)],
) -> dict[str, Any]:
    response = service.ingest_edge_segments(device=edge_auth.device, payload=payload)
    return success_response(response.model_dump(mode="json"))


@router.get(
    "/recording-media-jobs",
    response_model=SuccessEnvelope[EdgeMediaJobBatchResponse],
)
def list_edge_recording_media_jobs(
    edge_auth: Annotated[EdgeAuthContext, Depends(get_current_edge_device)],
    service: Annotated[RecordingPlaybackService, Depends(get_recording_playback_service)],
    limit: int = 10,
) -> dict[str, Any]:
    response = service.edge_jobs(device=edge_auth.device, limit=min(max(limit, 1), 50))
    return success_response(response.model_dump(mode="json"))


@router.post(
    "/recording-media-jobs/{job_id}/state",
    response_model=SuccessEnvelope[PlaybackJobResponse | ThumbnailResponse | ClipExportJobResponse],
)
def update_edge_recording_media_job_state(
    job_id: uuid.UUID,
    payload: EdgeJobStateRequest,
    edge_auth: Annotated[EdgeAuthContext, Depends(get_current_edge_device)],
    service: Annotated[RecordingPlaybackService, Depends(get_recording_playback_service)],
) -> dict[str, Any]:
    response = service.update_edge_job(device=edge_auth.device, job_id=job_id, payload=payload)
    return success_response(response.model_dump(mode="json"))


@router.post(
    "/recording-media-jobs/{job_id}/complete",
    response_model=SuccessEnvelope[PlaybackJobResponse | ThumbnailResponse | ClipExportJobResponse],
)
def complete_edge_recording_media_job(
    job_id: uuid.UUID,
    payload: EdgeMediaJobCompleteRequest,
    edge_auth: Annotated[EdgeAuthContext, Depends(get_current_edge_device)],
    service: Annotated[RecordingPlaybackService, Depends(get_recording_playback_service)],
) -> dict[str, Any]:
    response = service.complete_edge_job(device=edge_auth.device, job_id=job_id, payload=payload)
    return success_response(response.model_dump(mode="json"))


@router.post("/events", response_model=SuccessEnvelope[EdgeEventIngestResponse])
def ingest_edge_event(
    payload: EdgeEventIngestRequest,
    edge_auth: Annotated[EdgeAuthContext, Depends(get_current_edge_device)],
    service: Annotated[EventService, Depends(get_event_service)],
) -> dict[str, Any]:
    response = service.ingest_edge_event(device=edge_auth.device, payload=payload)
    return success_response(response.model_dump(mode="json"))


@router.post(
    "/demo-sessions/{demo_session_id}/events",
    response_model=SuccessEnvelope[EdgeEventIngestResponse],
)
def ingest_demo_event(
    demo_session_id: uuid.UUID,
    payload: EdgeEventIngestRequest,
    edge_auth: Annotated[EdgeAuthContext, Depends(get_current_edge_device)],
    event_service: Annotated[EventService, Depends(get_event_service)],
    pilot_service: Annotated[PilotService, Depends(get_pilot_service)],
) -> dict[str, Any]:
    demo_session = pilot_service.get_edge_demo_session(
        organization_id=edge_auth.organization_id,
        edge_device_id=edge_auth.device.id,
        demo_session_id=demo_session_id,
    )
    if payload.metadata.approved_demo_asset_id != demo_session.approved_asset_id:
        raise ApiError(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            code="DEMO_ASSET_MISMATCH",
            message="The approved Demo asset does not match this session.",
        )
    metadata = payload.metadata.model_copy(
        update={"simulated": True, "source": "approved_demo_video"}
    )
    demo_payload = payload.model_copy(update={"metadata": metadata})
    response = event_service.ingest_edge_event(
        device=edge_auth.device, payload=demo_payload, demo_session=demo_session
    )
    return success_response(response.model_dump(mode="json"))


@router.post("/metrics", response_model=SuccessEnvelope[EdgeMetricBatchResponse])
def ingest_edge_metrics(
    payload: EdgeMetricBatchRequest,
    edge_auth: Annotated[EdgeAuthContext, Depends(get_current_edge_device)],
    service: Annotated[MetricService, Depends(get_metric_service)],
) -> dict[str, Any]:
    response = service.ingest_edge_metrics(device=edge_auth.device, payload=payload)
    return success_response(response.model_dump(mode="json"))


@router.post(
    "/model-performance",
    response_model=SuccessEnvelope[PerformanceReportResponse],
)
def ingest_edge_model_performance(
    payload: PerformanceReportRequest,
    edge_auth: Annotated[EdgeAuthContext, Depends(get_current_edge_device)],
    session: Annotated[Session, Depends(get_db_session)],
) -> dict[str, Any]:
    service = ModelPerformanceService(session=session)
    item = service.record_performance(
        organization_id=edge_auth.organization_id,
        payload=payload,
        edge_device=edge_auth.device,
    )
    return success_response(service.performance_response(item).model_dump(mode="json"))


@router.post(
    "/events/{event_id}/media/uploads",
    status_code=status.HTTP_201_CREATED,
    response_model=SuccessEnvelope[EventMediaUploadCreateResponse],
)
def create_edge_event_media_upload(
    event_id: uuid.UUID,
    payload: EventMediaUploadCreateRequest,
    edge_auth: Annotated[EdgeAuthContext, Depends(get_current_edge_device)],
    service: Annotated[EventService, Depends(get_event_service)],
) -> dict[str, Any]:
    response = service.create_media_upload(
        device=edge_auth.device,
        event_id=event_id,
        payload=payload,
    )
    return success_response(response.model_dump(mode="json"))


@router.post(
    "/events/{event_id}/media/{media_id}/complete",
    response_model=SuccessEnvelope[EventMediaResponse],
)
def complete_edge_event_media_upload(
    event_id: uuid.UUID,
    media_id: uuid.UUID,
    payload: EventMediaCompleteRequest,
    edge_auth: Annotated[EdgeAuthContext, Depends(get_current_edge_device)],
    service: Annotated[EventService, Depends(get_event_service)],
) -> dict[str, Any]:
    media = service.complete_media_upload(
        device=edge_auth.device,
        event_id=event_id,
        media_id=media_id,
        payload=payload,
    )
    return success_response(service.media_response(media).model_dump(mode="json"))
