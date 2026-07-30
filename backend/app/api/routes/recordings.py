from __future__ import annotations

import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.dependencies.auth import AuthContext, get_current_auth, require_csrf, require_roles
from app.api.responses import success_response
from app.api.schemas.common import SuccessEnvelope
from app.api.schemas.v2_recording import (
    ClipExportJobCreateRequest,
    ClipExportJobResponse,
    EvidenceArchiveCreateRequest,
    EvidenceArchiveResponse,
    PlaybackJobCreateRequest,
    PlaybackJobResponse,
    ThumbnailRequest,
    ThumbnailResponse,
    TimelineAvailabilityQuery,
    TimelineAvailabilityResponse,
)
from app.core.config import Settings, get_settings
from app.db.enums import UserRole
from app.db.session import get_db_session
from app.services.recordings import RecordingPlaybackService
from app.services.storage import S3ObjectStorage

API_V1_PREFIX = get_settings().api_v1_prefix
router = APIRouter(prefix=API_V1_PREFIX, tags=["recordings"])
MUTATION_DEPENDENCY = require_roles(UserRole.OWNER, UserRole.ADMIN, UserRole.OPERATOR)


def get_recording_playback_service(
    session: Annotated[Session, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> RecordingPlaybackService:
    return RecordingPlaybackService(
        session=session,
        settings=settings,
        storage=S3ObjectStorage(settings=settings),
    )


@router.get(
    "/cameras/{camera_id}/timeline-availability",
    response_model=SuccessEnvelope[TimelineAvailabilityResponse],
)
def get_timeline_availability(
    camera_id: uuid.UUID,
    auth: Annotated[AuthContext, Depends(get_current_auth)],
    service: Annotated[RecordingPlaybackService, Depends(get_recording_playback_service)],
    from_time: str = Query(...),
    to_time: str = Query(...),
    include_gaps: bool = True,
    max_intervals: int = Query(default=500, ge=1, le=2000),
) -> dict[str, Any]:
    query = TimelineAvailabilityQuery.model_validate(
        {
            "camera_id": camera_id,
            "from_time": from_time,
            "to_time": to_time,
            "include_gaps": include_gaps,
            "max_intervals": max_intervals,
        }
    )
    response = service.timeline(organization_id=auth.organization_id, role=auth.role, query=query)
    return success_response(response.model_dump(mode="json"))


@router.post(
    "/cameras/{camera_id}/playback-jobs",
    status_code=status.HTTP_202_ACCEPTED,
    response_model=SuccessEnvelope[PlaybackJobResponse],
)
def create_playback_job(
    camera_id: uuid.UUID,
    payload: PlaybackJobCreateRequest,
    auth: Annotated[AuthContext, Depends(get_current_auth)],
    _csrf: Annotated[None, Depends(require_csrf)],
    service: Annotated[RecordingPlaybackService, Depends(get_recording_playback_service)],
) -> dict[str, Any]:
    scoped_payload = payload.model_copy(update={"camera_id": camera_id})
    response = service.create_playback_job(
        organization_id=auth.organization_id,
        user_id=auth.user.id,
        role=auth.role,
        payload=scoped_payload,
    )
    return success_response(response.model_dump(mode="json"))


@router.post(
    "/recording-thumbnails",
    status_code=status.HTTP_202_ACCEPTED,
    response_model=SuccessEnvelope[list[ThumbnailResponse]],
)
def create_recording_thumbnails(
    payload: ThumbnailRequest,
    auth: Annotated[AuthContext, Depends(get_current_auth)],
    _csrf: Annotated[None, Depends(require_csrf)],
    service: Annotated[RecordingPlaybackService, Depends(get_recording_playback_service)],
) -> dict[str, Any]:
    response = service.create_thumbnails(
        organization_id=auth.organization_id,
        user_id=auth.user.id,
        role=auth.role,
        payload=payload,
    )
    return success_response([item.model_dump(mode="json") for item in response])


@router.get(
    "/playback-jobs/{job_id}",
    response_model=SuccessEnvelope[PlaybackJobResponse],
)
def get_playback_job(
    job_id: uuid.UUID,
    auth: Annotated[AuthContext, Depends(get_current_auth)],
    session: Annotated[Session, Depends(get_db_session)],
    service: Annotated[RecordingPlaybackService, Depends(get_recording_playback_service)],
) -> dict[str, Any]:
    from sqlalchemy import select

    from app.db.models import RecordingPlaybackJob

    job = session.scalar(
        select(RecordingPlaybackJob).where(
            RecordingPlaybackJob.id == job_id,
            RecordingPlaybackJob.organization_id == auth.organization_id,
        )
    )
    if job is None:
        from app.api.errors import ApiError

        raise ApiError(
            status_code=404,
            code="PLAYBACK_JOB_NOT_FOUND",
            message="The playback job was not found.",
        )
    return success_response(service.playback_response(job).model_dump(mode="json"))


@router.post(
    "/cameras/{camera_id}/clip-export-jobs",
    status_code=status.HTTP_202_ACCEPTED,
    response_model=SuccessEnvelope[ClipExportJobResponse],
)
def create_clip_export_job(
    camera_id: uuid.UUID,
    payload: ClipExportJobCreateRequest,
    auth: Annotated[AuthContext, Depends(MUTATION_DEPENDENCY)],
    _csrf: Annotated[None, Depends(require_csrf)],
    service: Annotated[RecordingPlaybackService, Depends(get_recording_playback_service)],
) -> dict[str, Any]:
    scoped_payload = payload.model_copy(update={"camera_id": camera_id})
    response = service.create_clip_export_job(
        organization_id=auth.organization_id,
        user_id=auth.user.id,
        role=auth.role,
        payload=scoped_payload,
    )
    return success_response(response.model_dump(mode="json"))


@router.get(
    "/clip-export-jobs/{job_id}",
    response_model=SuccessEnvelope[ClipExportJobResponse],
)
def get_clip_export_job(
    job_id: uuid.UUID,
    auth: Annotated[AuthContext, Depends(get_current_auth)],
    service: Annotated[RecordingPlaybackService, Depends(get_recording_playback_service)],
) -> dict[str, Any]:
    response = service.get_clip_export_job(
        organization_id=auth.organization_id,
        role=auth.role,
        job_id=job_id,
    )
    return success_response(response.model_dump(mode="json"))


@router.post(
    "/evidence-archives",
    status_code=status.HTTP_201_CREATED,
    response_model=SuccessEnvelope[EvidenceArchiveResponse],
)
def create_evidence_archive(
    payload: EvidenceArchiveCreateRequest,
    auth: Annotated[AuthContext, Depends(MUTATION_DEPENDENCY)],
    _csrf: Annotated[None, Depends(require_csrf)],
    service: Annotated[RecordingPlaybackService, Depends(get_recording_playback_service)],
) -> dict[str, Any]:
    response = service.preserve_evidence(
        organization_id=auth.organization_id,
        user_id=auth.user.id,
        role=auth.role,
        payload=payload,
    )
    return success_response(response.model_dump(mode="json"))
