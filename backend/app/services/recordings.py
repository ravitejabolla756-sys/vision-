from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Literal, cast

from fastapi import status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.errors import ApiError
from app.api.schemas.v2_common import V2EffectivePermissions
from app.api.schemas.v2_recording import (
    ClipExportFailureCode,
    ClipExportJobCreateRequest,
    ClipExportJobResponse,
    ClipExportStatus,
    ClipResponse,
    ClipStatus,
    EdgeJobStateRequest,
    EdgeMediaJobBatchResponse,
    EdgeMediaJobCompleteRequest,
    EdgeMediaJobItem,
    EdgeRecordingSegmentBatchRequest,
    EdgeRecordingSegmentBatchResponse,
    EdgeRecordingSegmentItem,
    EdgeRecordingSegmentResult,
    EvidenceArchiveCreateRequest,
    EvidenceArchiveResponse,
    EvidenceArchiveStatus,
    PlaybackJobCreateRequest,
    PlaybackJobResponse,
    PlaybackJobStatus,
    ThumbnailRequest,
    ThumbnailResponse,
    ThumbnailStatus,
    TimelineAvailabilityQuery,
    TimelineAvailabilityResponse,
    TimelineGap,
    TimelineInterval,
)
from app.core.config import Settings
from app.db.enums import UserRole
from app.db.models import (
    AuditLog,
    Camera,
    Clip,
    ClipExportJob,
    EdgeDevice,
    EvidenceArchive,
    RecordingGap,
    RecordingPlaybackJob,
    RecordingSegment,
    RecordingThumbnail,
)
from app.services.storage import ObjectNotFoundError, ObjectStorage


@dataclass(slots=True)
class Coverage:
    segments: list[RecordingSegment]
    gaps: list[TimelineGap]


class RecordingSegmentService:
    def __init__(self, *, session: Session) -> None:
        self.session = session

    def ingest_edge_segments(
        self,
        *,
        device: EdgeDevice,
        payload: EdgeRecordingSegmentBatchRequest,
    ) -> EdgeRecordingSegmentBatchResponse:
        results: list[EdgeRecordingSegmentResult] = []
        accepted = 0
        duplicates = 0
        for item in payload.segments:
            camera = self.session.scalar(
                select(Camera)
                .where(
                    Camera.id == item.camera_id,
                    Camera.organization_id == device.organization_id,
                    Camera.edge_device_id == device.id,
                    Camera.enabled.is_(True),
                    Camera.deleted_at.is_(None),
                )
                .with_for_update()
            )
            if camera is None:
                raise ApiError(
                    status_code=status.HTTP_404_NOT_FOUND,
                    code="RECORDING_CAMERA_NOT_ASSIGNED",
                    message="The recording camera was not found for this Edge device.",
                )
            if camera.site_id is None or camera.site_id != item.site_id:
                raise ApiError(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    code="RECORDING_SITE_MISMATCH",
                    message="The recording site does not match the assigned camera.",
                )
            existing = self.session.scalar(
                select(RecordingSegment).where(
                    RecordingSegment.organization_id == device.organization_id,
                    RecordingSegment.camera_id == camera.id,
                    RecordingSegment.edge_segment_id == item.edge_segment_id,
                )
            )
            if existing is not None:
                if not self._matches(existing, item, device):
                    raise ApiError(
                        status_code=status.HTTP_409_CONFLICT,
                        code="RECORDING_SEGMENT_CONFLICT",
                        message=(
                            "The recording segment id was already used with different metadata."
                        ),
                    )
                duplicates += 1
                results.append(
                    EdgeRecordingSegmentResult(
                        edge_segment_id=item.edge_segment_id,
                        recording_segment_id=existing.id,
                        status="duplicate",
                    )
                )
                continue
            overlap = self.session.scalar(
                select(RecordingSegment.id).where(
                    RecordingSegment.organization_id == device.organization_id,
                    RecordingSegment.camera_id == camera.id,
                    RecordingSegment.status.notin_(("deleted", "expired")),
                    RecordingSegment.started_at < item.ended_at,
                    RecordingSegment.ended_at > item.started_at,
                )
            )
            if overlap is not None:
                raise ApiError(
                    status_code=status.HTTP_409_CONFLICT,
                    code="RECORDING_SEGMENT_OVERLAP",
                    message="A recording segment already covers this camera time range.",
                )
            segment = RecordingSegment(
                organization_id=device.organization_id,
                site_id=camera.site_id,
                edge_device_id=device.id,
                camera_id=camera.id,
                edge_segment_id=item.edge_segment_id,
                started_at=item.started_at,
                ended_at=item.ended_at,
                duration_ms=item.duration_ms,
                codec=item.codec,
                container=item.container,
                width=item.width,
                height=item.height,
                byte_size=item.byte_size,
                checksum_sha256=item.checksum_sha256,
                edge_locator=item.edge_locator,
                storage_tier="edge_local",
                status="available",
                expires_at=item.expires_at,
            )
            self.session.add(segment)
            self.session.flush()
            accepted += 1
            results.append(
                EdgeRecordingSegmentResult(
                    edge_segment_id=item.edge_segment_id,
                    recording_segment_id=segment.id,
                    status="accepted",
                )
            )
        self.session.commit()
        return EdgeRecordingSegmentBatchResponse(
            accepted_count=accepted,
            duplicate_count=duplicates,
            results=results,
        )

    @staticmethod
    def _matches(
        existing: RecordingSegment,
        item: EdgeRecordingSegmentItem,
        device: EdgeDevice,
    ) -> bool:
        return (
            existing.organization_id == device.organization_id
            and existing.edge_device_id == device.id
            and existing.site_id == item.site_id
            and existing.camera_id == item.camera_id
            and _utc(existing.started_at) == _utc(item.started_at)
            and _utc(existing.ended_at) == _utc(item.ended_at)
            and existing.duration_ms == item.duration_ms
            and existing.codec == item.codec
            and existing.container == item.container
            and existing.width == item.width
            and existing.height == item.height
            and existing.byte_size == item.byte_size
            and existing.checksum_sha256 == item.checksum_sha256
            and existing.edge_locator == item.edge_locator
            and existing.status == "available"
            and _utc(existing.expires_at) == _utc(item.expires_at)
        )


class RecordingPlaybackService:
    def __init__(self, *, session: Session, settings: Settings, storage: ObjectStorage) -> None:
        self.session = session
        self.settings = settings
        self.storage = storage

    def timeline(
        self,
        *,
        organization_id: uuid.UUID,
        role: UserRole,
        query: TimelineAvailabilityQuery,
    ) -> TimelineAvailabilityResponse:
        camera = self._camera(organization_id=organization_id, camera_id=query.camera_id)
        coverage = self._coverage(camera=camera, started_at=query.from_time, ended_at=query.to_time)
        intervals = self._intervals(coverage.segments, query.from_time, query.to_time)
        availability: Literal["none", "partial", "complete", "unknown"] = "none"
        if intervals:
            availability = "complete" if not coverage.gaps else "partial"
        return TimelineAvailabilityResponse(
            organization_id=organization_id,
            site_id=cast(uuid.UUID, camera.site_id),
            edge_device_id=camera.edge_device_id,
            camera_id=camera.id,
            from_time=query.from_time,
            to_time=query.to_time,
            availability=availability,
            intervals=intervals[: query.max_intervals],
            gaps=coverage.gaps[: query.max_intervals] if query.include_gaps else [],
            generated_at=datetime.now(UTC),
            permissions=self._permissions(role),
            failure=None,
        )

    def create_playback_job(
        self,
        *,
        organization_id: uuid.UUID,
        user_id: uuid.UUID,
        role: UserRole,
        payload: PlaybackJobCreateRequest,
    ) -> PlaybackJobResponse:
        if not self._permissions(role).can_view_recordings:
            raise self._forbidden()
        existing = self.session.scalar(
            select(RecordingPlaybackJob).where(
                RecordingPlaybackJob.organization_id == organization_id,
                RecordingPlaybackJob.idempotency_key == payload.idempotency_key,
            )
        )
        if existing is not None:
            return self.playback_response(existing)
        camera = self._camera(organization_id=organization_id, camera_id=payload.camera_id)
        coverage = self._coverage(
            camera=camera, started_at=payload.started_at, ended_at=payload.ended_at
        )
        if not coverage.segments or coverage.gaps:
            raise ApiError(
                status_code=status.HTTP_409_CONFLICT,
                code="PLAYBACK_RANGE_HAS_GAPS",
                message=(
                    "The requested playback range must have continuous "
                    "finalized recording coverage."
                ),
            )
        job = RecordingPlaybackJob(
            organization_id=organization_id,
            site_id=cast(uuid.UUID, camera.site_id),
            edge_device_id=camera.edge_device_id,
            camera_id=camera.id,
            requested_by_user_id=user_id,
            idempotency_key=payload.idempotency_key,
            started_at=payload.started_at,
            ended_at=payload.ended_at,
            status="REQUESTED",
            package_format=payload.package_format,
            playback_expires_at=datetime.now(UTC) + timedelta(hours=24),
            source_segment_ids=",".join(str(segment.id) for segment in coverage.segments),
        )
        self.session.add(job)
        self.session.flush()
        self._audit(
            organization_id,
            user_id,
            "recording.playback.requested",
            "recording_playback_job",
            job.id,
        )
        self.session.commit()
        return self.playback_response(job)

    def playback_response(self, job: RecordingPlaybackJob) -> PlaybackJobResponse:
        access_url = None
        access_expires_at = None
        if job.status == "READY" and job.asset_storage_key is not None:
            access_url = self.storage.presigned_get(
                key=job.asset_storage_key,
                expires_in_seconds=self.settings.media_download_url_ttl_seconds,
            )
            access_expires_at = datetime.now(UTC) + timedelta(
                seconds=self.settings.media_download_url_ttl_seconds
            )
        return PlaybackJobResponse(
            id=job.id,
            organization_id=job.organization_id,
            site_id=job.site_id,
            edge_device_id=job.edge_device_id,
            camera_id=job.camera_id,
            requested_by_user_id=job.requested_by_user_id,
            started_at=job.started_at,
            ended_at=job.ended_at,
            status=cast(PlaybackJobStatus, job.status),
            package_format="mp4",
            playback_expires_at=job.playback_expires_at,
            failure_code=cast(ClipExportFailureCode, job.failure_code),
            ready_at=job.ready_at,
            access_url=access_url,
            access_expires_at=access_expires_at,
            created_at=job.created_at,
            updated_at=job.updated_at,
        )

    def create_clip_export_job(
        self,
        *,
        organization_id: uuid.UUID,
        user_id: uuid.UUID,
        role: UserRole,
        payload: ClipExportJobCreateRequest,
    ) -> ClipExportJobResponse:
        if not self._permissions(role).can_export_clips:
            raise self._forbidden()
        existing = self.session.scalar(
            select(ClipExportJob).where(
                ClipExportJob.organization_id == organization_id,
                ClipExportJob.idempotency_key == payload.idempotency_key,
            )
        )
        if existing is not None:
            return self.clip_export_response(existing)
        camera = self._camera(organization_id=organization_id, camera_id=payload.camera_id)
        coverage = self._coverage(
            camera=camera, started_at=payload.started_at, ended_at=payload.ended_at
        )
        if not coverage.segments:
            raise ApiError(
                status_code=status.HTTP_409_CONFLICT,
                code="CLIP_EXPORT_SOURCE_UNAVAILABLE",
                message=(
                    "The requested clip export range does not contain finalized recording segments."
                ),
            )
        job = ClipExportJob(
            organization_id=organization_id,
            site_id=cast(uuid.UUID, camera.site_id),
            edge_device_id=camera.edge_device_id,
            camera_id=camera.id,
            requested_by_user_id=user_id,
            idempotency_key=payload.idempotency_key,
            title=payload.title,
            started_at=payload.started_at,
            ended_at=payload.ended_at,
            status="queued",
            expires_at=datetime.now(UTC) + timedelta(days=7),
        )
        self.session.add(job)
        self.session.flush()
        self._audit(
            organization_id,
            user_id,
            "recording.clip_export.requested",
            "clip_export_job",
            job.id,
        )
        self.session.commit()
        return self.clip_export_response(job)

    def get_clip_export_job(
        self, *, organization_id: uuid.UUID, role: UserRole, job_id: uuid.UUID
    ) -> ClipExportJobResponse:
        if not self._permissions(role).can_view_recordings:
            raise self._forbidden()
        job = self.session.scalar(
            select(ClipExportJob).where(
                ClipExportJob.id == job_id,
                ClipExportJob.organization_id == organization_id,
            )
        )
        if job is None:
            raise ApiError(
                status_code=404,
                code="CLIP_EXPORT_JOB_NOT_FOUND",
                message="The clip export job was not found.",
            )
        return self.clip_export_response(job)

    def clip_export_response(self, job: ClipExportJob) -> ClipExportJobResponse:
        return ClipExportJobResponse(
            id=job.id,
            organization_id=job.organization_id,
            site_id=job.site_id,
            edge_device_id=job.edge_device_id,
            camera_id=job.camera_id,
            requested_by_user_id=job.requested_by_user_id,
            idempotency_key=job.idempotency_key,
            title=job.title,
            started_at=job.started_at,
            ended_at=job.ended_at,
            status=cast(ClipExportStatus, job.status),
            output_clip_id=job.output_clip_id,
            output_clip=self.clip_response(job.output_clip)
            if job.output_clip is not None
            else None,
            failure_code=cast(ClipExportFailureCode, job.failure_code),
            processing_started_at=job.processing_started_at,
            completed_at=job.completed_at,
            failed_at=job.failed_at,
            cancelled_at=job.cancelled_at,
            expires_at=job.expires_at,
            created_at=job.created_at,
            updated_at=job.updated_at,
        )

    def clip_response(self, clip: Clip) -> ClipResponse:
        access_url = None
        access_expires_at = None
        if clip.status == "ready" and clip.storage_key is not None:
            access_url = self.storage.presigned_get(
                key=clip.storage_key,
                expires_in_seconds=self.settings.media_download_url_ttl_seconds,
            )
            access_expires_at = datetime.now(UTC) + timedelta(
                seconds=self.settings.media_download_url_ttl_seconds
            )
        return ClipResponse(
            id=clip.id,
            organization_id=clip.organization_id,
            camera_id=clip.camera_id,
            event_id=clip.event_id,
            requested_by_user_id=clip.requested_by_user_id,
            title=clip.title,
            started_at=clip.started_at,
            ended_at=clip.ended_at,
            status=cast(ClipStatus, clip.status),
            content_type=clip.content_type,
            size_bytes=clip.size_bytes,
            checksum_sha256=clip.checksum_sha256,
            retention_expires_at=clip.retention_expires_at,
            revoked_at=clip.revoked_at,
            access_url=access_url,
            access_expires_at=access_expires_at,
            created_at=clip.created_at,
            updated_at=clip.updated_at,
        )

    def edge_jobs(self, *, device: EdgeDevice, limit: int = 10) -> EdgeMediaJobBatchResponse:
        playback_jobs = list(
            self.session.scalars(
                select(RecordingPlaybackJob)
                .where(
                    RecordingPlaybackJob.organization_id == device.organization_id,
                    RecordingPlaybackJob.edge_device_id == device.id,
                    RecordingPlaybackJob.status.in_(
                        ("REQUESTED", "CLAIMED", "PREPARING", "UPLOADING")
                    ),
                )
                .order_by(RecordingPlaybackJob.created_at.asc())
                .limit(limit)
            )
        )
        jobs = [self._edge_job(job) for job in playback_jobs]
        remaining = max(0, limit - len(jobs))
        if remaining:
            thumbnail_jobs = list(
                self.session.scalars(
                    select(RecordingThumbnail)
                    .where(
                        RecordingThumbnail.organization_id == device.organization_id,
                        RecordingThumbnail.edge_device_id == device.id,
                        RecordingThumbnail.status.in_(("REQUESTED", "CLAIMED")),
                    )
                    .order_by(RecordingThumbnail.created_at.asc())
                    .limit(remaining)
                )
            )
            jobs.extend(self._edge_thumbnail_job(item) for item in thumbnail_jobs)
        remaining = max(0, limit - len(jobs))
        if remaining:
            export_jobs = list(
                self.session.scalars(
                    select(ClipExportJob)
                    .where(
                        ClipExportJob.organization_id == device.organization_id,
                        ClipExportJob.edge_device_id == device.id,
                        ClipExportJob.status.in_(("queued", "running")),
                    )
                    .order_by(ClipExportJob.created_at.asc())
                    .limit(remaining)
                )
            )
            jobs.extend(self._edge_clip_export_job(item) for item in export_jobs)
        return EdgeMediaJobBatchResponse(jobs=jobs)

    def update_edge_job(
        self,
        *,
        device: EdgeDevice,
        job_id: uuid.UUID,
        payload: EdgeJobStateRequest,
    ) -> PlaybackJobResponse | ThumbnailResponse | ClipExportJobResponse:
        try:
            job = self._edge_playback_job(device=device, job_id=job_id)
        except ApiError as exc:
            if exc.code != "PLAYBACK_JOB_NOT_FOUND":
                raise
            try:
                thumbnail = self._edge_thumbnail(device=device, job_id=job_id)
            except ApiError as thumb_exc:
                if thumb_exc.code != "MEDIA_JOB_NOT_FOUND":
                    raise
                export_job = self._edge_clip_export(device=device, job_id=job_id)
                return self._update_edge_clip_export_job(job=export_job, payload=payload)
            return self._update_edge_thumbnail_job(thumbnail=thumbnail, payload=payload)
        return self._update_edge_playback_job(job=job, payload=payload)

    def complete_edge_job(
        self,
        *,
        device: EdgeDevice,
        job_id: uuid.UUID,
        payload: EdgeMediaJobCompleteRequest,
    ) -> PlaybackJobResponse | ThumbnailResponse | ClipExportJobResponse:
        try:
            job = self._edge_playback_job(device=device, job_id=job_id)
        except ApiError as exc:
            if exc.code != "PLAYBACK_JOB_NOT_FOUND":
                raise
            try:
                thumbnail = self._edge_thumbnail(device=device, job_id=job_id)
            except ApiError as thumb_exc:
                if thumb_exc.code != "MEDIA_JOB_NOT_FOUND":
                    raise
                export_job = self._edge_clip_export(device=device, job_id=job_id)
                return self._complete_edge_clip_export_job(job=export_job, payload=payload)
            return self._complete_edge_thumbnail_job(thumbnail=thumbnail, payload=payload)
        return self._complete_edge_playback_job(job=job, payload=payload)

    def _update_edge_playback_job(
        self, *, job: RecordingPlaybackJob, payload: EdgeJobStateRequest
    ) -> PlaybackJobResponse:
        now = datetime.now(UTC)
        if payload.status == "CLAIMED" and job.status in {"REQUESTED", "CLAIMED"}:
            job.status = "CLAIMED"
            if job.claimed_at is None:
                job.claimed_at = now
        elif payload.status in {"PREPARING", "UPLOADING"} and job.status in {
            "REQUESTED",
            "CLAIMED",
            "PREPARING",
            "UPLOADING",
        }:
            job.status = payload.status
        elif payload.status == "FAILED":
            job.status = "FAILED"
            job.failure_code = payload.failure_code or "export_failed"
            job.failed_at = now
        else:
            raise ApiError(
                status_code=409,
                code="PLAYBACK_JOB_STATE_CONFLICT",
                message="The job state transition is invalid.",
            )
        self.session.commit()
        return self.playback_response(job)

    def _complete_edge_playback_job(
        self, *, job: RecordingPlaybackJob, payload: EdgeMediaJobCompleteRequest
    ) -> PlaybackJobResponse:
        if job.status not in {"CLAIMED", "PREPARING", "UPLOADING"}:
            raise ApiError(
                status_code=409,
                code="PLAYBACK_JOB_STATE_CONFLICT",
                message="The job cannot be completed in its current state.",
            )
        job.status = "READY"
        job.asset_content_type = payload.content_type
        job.asset_size_bytes = payload.size_bytes
        job.asset_sha256 = payload.checksum_sha256
        job.ready_at = datetime.now(UTC)
        if job.asset_storage_key is None:
            job.asset_storage_key = self._playback_key(job)
        self.session.commit()
        return self.playback_response(job)

    def _update_edge_clip_export_job(
        self, *, job: ClipExportJob, payload: EdgeJobStateRequest
    ) -> ClipExportJobResponse:
        now = datetime.now(UTC)
        if payload.status == "CLAIMED" and job.status == "queued":
            job.status = "running"
            job.processing_started_at = now
        elif payload.status in {"PREPARING", "UPLOADING"} and job.status in {"queued", "running"}:
            job.status = "running"
            if job.processing_started_at is None:
                job.processing_started_at = now
        elif payload.status == "FAILED":
            job.status = "failed"
            job.failure_code = self._clip_export_failure(payload.failure_code)
            job.failed_at = now
        else:
            raise ApiError(
                status_code=409,
                code="CLIP_EXPORT_JOB_STATE_CONFLICT",
                message="The clip export job state transition is invalid.",
            )
        self.session.commit()
        return self.clip_export_response(job)

    def _complete_edge_clip_export_job(
        self, *, job: ClipExportJob, payload: EdgeMediaJobCompleteRequest
    ) -> ClipExportJobResponse:
        if job.status not in {"queued", "running"}:
            raise ApiError(
                status_code=409,
                code="CLIP_EXPORT_JOB_STATE_CONFLICT",
                message="The clip export job cannot be completed in its current state.",
            )
        if payload.content_type != "video/mp4":
            raise ApiError(
                status_code=422,
                code="CLIP_EXPORT_CONTENT_TYPE_UNSUPPORTED",
                message="Clip exports must complete as MP4 video.",
            )
        storage_key = self._clip_export_key(job)
        try:
            metadata = self.storage.head_object(key=storage_key)
        except ObjectNotFoundError as exc:
            job.status = "failed"
            job.failure_code = "export_failed"
            job.failed_at = datetime.now(UTC)
            self.session.commit()
            raise ApiError(
                status_code=409,
                code="CLIP_EXPORT_OBJECT_MISSING",
                message="The uploaded clip export object was not found.",
            ) from exc
        if (
            metadata.size_bytes != payload.size_bytes
            or metadata.content_type != payload.content_type
        ):
            job.status = "failed"
            job.failure_code = "export_failed"
            job.failed_at = datetime.now(UTC)
            self.session.commit()
            raise ApiError(
                status_code=409,
                code="CLIP_EXPORT_OBJECT_METADATA_MISMATCH",
                message="The uploaded clip export metadata did not match completion metadata.",
            )
        clip = Clip(
            organization_id=job.organization_id,
            camera_id=job.camera_id,
            requested_by_user_id=job.requested_by_user_id,
            title=job.title,
            started_at=job.started_at,
            ended_at=job.ended_at,
            status="ready",
            storage_key=storage_key,
            content_type=payload.content_type,
            size_bytes=payload.size_bytes,
            checksum_sha256=payload.checksum_sha256,
            retention_expires_at=job.expires_at,
        )
        self.session.add(clip)
        self.session.flush()
        job.output_clip_id = clip.id
        job.status = "completed"
        job.completed_at = datetime.now(UTC)
        self._audit(
            job.organization_id,
            job.requested_by_user_id,
            "recording.clip_export.completed",
            "clip_export_job",
            job.id,
        )
        self.session.commit()
        return self.clip_export_response(job)

    def _update_edge_thumbnail_job(
        self, *, thumbnail: RecordingThumbnail, payload: EdgeJobStateRequest
    ) -> ThumbnailResponse:
        now = datetime.now(UTC)
        if payload.status == "CLAIMED" and thumbnail.status == "REQUESTED":
            thumbnail.status = "CLAIMED"
        elif payload.status in {"PREPARING", "UPLOADING"} and thumbnail.status in {
            "REQUESTED",
            "CLAIMED",
        }:
            thumbnail.status = "CLAIMED"
        elif payload.status == "FAILED":
            thumbnail.status = "FAILED"
            thumbnail.failure_code = payload.failure_code or "thumbnail_failed"
            thumbnail.failed_at = now
        else:
            raise ApiError(
                status_code=409,
                code="THUMBNAIL_JOB_STATE_CONFLICT",
                message="The thumbnail job state transition is invalid.",
            )
        self.session.commit()
        return self.thumbnail_response(thumbnail)

    def _complete_edge_thumbnail_job(
        self, *, thumbnail: RecordingThumbnail, payload: EdgeMediaJobCompleteRequest
    ) -> ThumbnailResponse:
        if thumbnail.status not in {"REQUESTED", "CLAIMED"}:
            raise ApiError(
                status_code=409,
                code="THUMBNAIL_JOB_STATE_CONFLICT",
                message="The thumbnail job cannot be completed in its current state.",
            )
        thumbnail.status = "READY"
        thumbnail.content_type = payload.content_type
        thumbnail.byte_size = payload.size_bytes
        thumbnail.checksum_sha256 = payload.checksum_sha256
        if thumbnail.storage_key is None:
            thumbnail.storage_key = self._thumbnail_key(thumbnail)
        self.session.commit()
        return self.thumbnail_response(thumbnail)

    def create_thumbnails(
        self,
        *,
        organization_id: uuid.UUID,
        user_id: uuid.UUID,
        role: UserRole,
        payload: ThumbnailRequest,
    ) -> list[ThumbnailResponse]:
        if not self._permissions(role).can_view_recordings:
            raise self._forbidden()
        camera = self._camera(organization_id=organization_id, camera_id=payload.camera_id)
        segments = self._segments(
            camera=camera, started_at=payload.from_time, ended_at=payload.to_time
        )
        buckets = {
            segment.started_at.replace(second=0, microsecond=0) for segment in segments[:200]
        }
        existing_by_bucket = {
            item.bucket_started_at: item
            for item in self.session.scalars(
                select(RecordingThumbnail).where(
                    RecordingThumbnail.organization_id == organization_id,
                    RecordingThumbnail.camera_id == camera.id,
                    RecordingThumbnail.bucket_started_at.in_(buckets),
                )
            )
        }
        created: list[RecordingThumbnail] = []
        created_by_bucket: dict[datetime, RecordingThumbnail] = {}
        pending_by_bucket: dict[datetime, RecordingThumbnail] = {}
        for segment in segments[:200]:
            bucket = segment.started_at.replace(second=0, microsecond=0)
            if bucket in created_by_bucket:
                continue
            existing = pending_by_bucket.get(bucket) or existing_by_bucket.get(bucket)
            if existing is not None:
                created_by_bucket[bucket] = existing
                continue
            thumb = RecordingThumbnail(
                organization_id=organization_id,
                site_id=cast(uuid.UUID, camera.site_id),
                edge_device_id=camera.edge_device_id,
                camera_id=camera.id,
                source_segment_id=segment.id,
                requested_by_user_id=user_id,
                bucket_started_at=bucket,
                capture_timestamp=segment.started_at,
                status="REQUESTED",
                width=payload.width,
                height=payload.height,
                byte_size=0,
                expires_at=datetime.now(UTC) + timedelta(hours=24),
            )
            self.session.add(thumb)
            pending_by_bucket[bucket] = thumb
            created_by_bucket[bucket] = thumb
        self.session.commit()
        return [self.thumbnail_response(item) for item in created_by_bucket.values()]
        return [self.thumbnail_response(item) for item in created]

    def thumbnail_response(self, item: RecordingThumbnail) -> ThumbnailResponse:
        access_url = None
        access_expires_at = None
        if item.status == "READY" and item.storage_key is not None:
            access_url = self.storage.presigned_get(
                key=item.storage_key,
                expires_in_seconds=self.settings.media_download_url_ttl_seconds,
            )
            access_expires_at = datetime.now(UTC) + timedelta(
                seconds=self.settings.media_download_url_ttl_seconds
            )
        return ThumbnailResponse(
            id=item.id,
            camera_id=item.camera_id,
            capture_timestamp=item.capture_timestamp,
            status=cast(ThumbnailStatus, item.status),
            width=item.width,
            height=item.height,
            access_url=access_url,
            access_expires_at=access_expires_at,
            failure_code=item.failure_code,
        )

    def preserve_evidence(
        self,
        *,
        organization_id: uuid.UUID,
        user_id: uuid.UUID,
        role: UserRole,
        payload: EvidenceArchiveCreateRequest,
    ) -> EvidenceArchiveResponse:
        if role not in {UserRole.OWNER, UserRole.ADMIN, UserRole.OPERATOR}:
            raise self._forbidden()
        clip = self.session.scalar(
            select(Clip).where(Clip.id == payload.clip_id, Clip.organization_id == organization_id)
        )
        if clip is None or clip.status != "ready" or clip.storage_key is None:
            raise ApiError(
                status_code=404, code="CLIP_NOT_READY", message="The completed clip was not found."
            )
        existing = self.session.scalar(
            select(EvidenceArchive).where(
                EvidenceArchive.organization_id == organization_id,
                EvidenceArchive.clip_id == clip.id,
            )
        )
        if existing is not None:
            return self.evidence_response(existing)
        camera = self._camera(organization_id=organization_id, camera_id=clip.camera_id)
        segments = self._segments(camera=camera, started_at=clip.started_at, ended_at=clip.ended_at)
        if clip.size_bytes is None or clip.checksum_sha256 is None or clip.content_type is None:
            raise ApiError(
                status_code=409,
                code="CLIP_EXPORT_VERIFICATION_INCOMPLETE",
                message=(
                    "The clip cannot be preserved until size, checksum and content type are known."
                ),
            )
        evidence_key = f"{organization_id}/evidence/{clip.id}.mp4"
        try:
            verified = self.storage.copy_object_verified(
                source_key=clip.storage_key,
                destination_key=evidence_key,
                content_type=clip.content_type,
                expected_size_bytes=clip.size_bytes,
                expected_checksum_sha256=clip.checksum_sha256,
            )
        except ObjectNotFoundError as exc:
            raise ApiError(
                status_code=409,
                code="EVIDENCE_OBJECT_VERIFICATION_FAILED",
                message="The evidence object could not be independently verified.",
            ) from exc
        if (
            verified.size_bytes != clip.size_bytes
            or verified.content_type != clip.content_type
            or verified.checksum != clip.checksum_sha256
        ):
            raise ApiError(
                status_code=409,
                code="EVIDENCE_OBJECT_VERIFICATION_FAILED",
                message="The evidence object failed checksum, size or content-type verification.",
            )
        archive = EvidenceArchive(
            organization_id=organization_id,
            site_id=cast(uuid.UUID, camera.site_id),
            camera_id=camera.id,
            clip_id=clip.id,
            created_by_user_id=user_id,
            related_event_id=payload.related_event_id or clip.event_id,
            related_incident_id=payload.related_incident_id,
            requested_started_at=clip.started_at,
            requested_ended_at=clip.ended_at,
            actual_started_at=clip.started_at,
            actual_ended_at=clip.ended_at,
            source_segment_ids=",".join(str(segment.id) for segment in segments),
            storage_key=evidence_key,
            checksum_sha256=verified.checksum,
            byte_size=verified.size_bytes,
            media_format="mp4",
            codec=segments[0].codec if segments else None,
            status="AVAILABLE",
            protection_status="evidence_linked",
        )
        self.session.add(archive)
        self._audit(
            organization_id, user_id, "evidence.archive.created", "evidence_archive", archive.id
        )
        self.session.commit()
        return self.evidence_response(archive)

    @staticmethod
    def evidence_response(item: EvidenceArchive) -> EvidenceArchiveResponse:
        return EvidenceArchiveResponse(
            id=item.id,
            organization_id=item.organization_id,
            site_id=item.site_id,
            camera_id=item.camera_id,
            clip_id=item.clip_id,
            created_by_user_id=item.created_by_user_id,
            related_event_id=item.related_event_id,
            related_incident_id=item.related_incident_id,
            requested_started_at=item.requested_started_at,
            requested_ended_at=item.requested_ended_at,
            actual_started_at=item.actual_started_at,
            actual_ended_at=item.actual_ended_at,
            checksum_sha256=item.checksum_sha256,
            byte_size=item.byte_size,
            media_format=item.media_format,
            codec=item.codec,
            status=cast(EvidenceArchiveStatus, item.status),
            protection_status=item.protection_status,
            failure_code=item.failure_code,
            created_at=item.created_at,
            updated_at=item.updated_at,
        )

    def _edge_job(self, job: RecordingPlaybackJob) -> EdgeMediaJobItem:
        if job.asset_storage_key is None:
            job.asset_storage_key = self._playback_key(job)
            self.session.flush()
        source_segments = self._source_segments(job)
        return EdgeMediaJobItem(
            job_id=job.id,
            job_type="playback",
            camera_id=job.camera_id,
            site_id=job.site_id,
            started_at=job.started_at,
            ended_at=job.ended_at,
            package_format=job.package_format,
            source_segments=self._edge_source_segment_payloads(source_segments),
            upload_url=self.storage.presigned_put(
                key=job.asset_storage_key,
                content_type="video/mp4",
                expires_in_seconds=self.settings.media_upload_url_ttl_seconds,
            ),
            upload_headers={"Content-Type": "video/mp4"},
            storage_key=job.asset_storage_key,
            content_type="video/mp4",
        )

    def _edge_thumbnail_job(self, item: RecordingThumbnail) -> EdgeMediaJobItem:
        if item.storage_key is None:
            item.storage_key = self._thumbnail_key(item)
            self.session.flush()
        segment = self.session.get(RecordingSegment, item.source_segment_id)
        source_segments: list[RecordingSegment] = []
        started_at = item.capture_timestamp
        ended_at = item.capture_timestamp + timedelta(seconds=1)
        if segment is not None and segment.organization_id == item.organization_id:
            source_segments = [segment]
            started_at = segment.started_at
            ended_at = segment.ended_at
        return EdgeMediaJobItem(
            job_id=item.id,
            job_type="thumbnail",
            camera_id=item.camera_id,
            site_id=item.site_id,
            started_at=started_at,
            ended_at=ended_at,
            package_format="jpeg",
            source_segments=self._edge_source_segment_payloads(source_segments),
            upload_url=self.storage.presigned_put(
                key=item.storage_key,
                content_type="image/jpeg",
                expires_in_seconds=self.settings.media_upload_url_ttl_seconds,
            ),
            upload_headers={"Content-Type": "image/jpeg"},
            storage_key=item.storage_key,
            content_type="image/jpeg",
            width=item.width,
            height=item.height,
        )

    def _edge_clip_export_job(self, job: ClipExportJob) -> EdgeMediaJobItem:
        source_segments = self._segments(
            camera=job.camera, started_at=job.started_at, ended_at=job.ended_at
        )
        return EdgeMediaJobItem(
            job_id=job.id,
            job_type="clip_export",
            camera_id=job.camera_id,
            site_id=job.site_id,
            started_at=job.started_at,
            ended_at=job.ended_at,
            package_format="mp4",
            source_segments=self._edge_source_segment_payloads(source_segments),
            upload_url=self.storage.presigned_put(
                key=self._clip_export_key(job),
                content_type="video/mp4",
                expires_in_seconds=self.settings.media_upload_url_ttl_seconds,
            ),
            upload_headers={"Content-Type": "video/mp4"},
            storage_key=self._clip_export_key(job),
            content_type="video/mp4",
        )

    @staticmethod
    def _edge_source_segment_payloads(segments: list[RecordingSegment]) -> list[dict[str, object]]:
        return [
            {
                "recording_segment_id": str(segment.id),
                "edge_segment_id": segment.edge_segment_id,
                "edge_locator": segment.edge_locator,
                "started_at": segment.started_at.isoformat(),
                "ended_at": segment.ended_at.isoformat(),
                "checksum_sha256": segment.checksum_sha256,
                "codec": segment.codec,
                "container": segment.container,
            }
            for segment in segments
        ]

    def _coverage(self, *, camera: Camera, started_at: datetime, ended_at: datetime) -> Coverage:
        segments = self._segments(camera=camera, started_at=started_at, ended_at=ended_at)
        intervals = self._intervals(segments, started_at, ended_at)
        gaps = self._computed_gaps(started_at, ended_at, intervals)
        for gap in self.session.scalars(
            select(RecordingGap).where(
                RecordingGap.organization_id == camera.organization_id,
                RecordingGap.camera_id == camera.id,
                RecordingGap.started_at < ended_at,
                (RecordingGap.ended_at.is_(None) | (RecordingGap.ended_at > started_at)),
            )
        ):
            gap_end = gap.ended_at or ended_at
            gaps.append(
                TimelineGap(
                    started_at=max(_utc(gap.started_at), _utc(started_at)),
                    ended_at=min(_utc(gap_end), _utc(ended_at)),
                    reason="edge_offline" if gap.recovery_status == "open" else "missing_segment",
                )
            )
        gaps.sort(key=lambda item: item.started_at)
        return Coverage(segments=segments, gaps=gaps)

    def _segments(
        self, *, camera: Camera, started_at: datetime, ended_at: datetime
    ) -> list[RecordingSegment]:
        return list(
            self.session.scalars(
                select(RecordingSegment)
                .where(
                    RecordingSegment.organization_id == camera.organization_id,
                    RecordingSegment.camera_id == camera.id,
                    RecordingSegment.status == "available",
                    RecordingSegment.started_at < ended_at,
                    RecordingSegment.ended_at > started_at,
                )
                .order_by(RecordingSegment.started_at.asc())
            )
        )

    @staticmethod
    def _intervals(
        segments: list[RecordingSegment], from_time: datetime, to_time: datetime
    ) -> list[TimelineInterval]:
        intervals: list[TimelineInterval] = []
        current_start: datetime | None = None
        current_end: datetime | None = None
        current_count = 0
        current_bytes = 0
        current_expiry: datetime | None = None
        for segment in segments:
            start = max(_utc(segment.started_at), _utc(from_time))
            end = min(_utc(segment.ended_at), _utc(to_time))
            if end <= start:
                continue
            if current_start is None or current_end is None or start > current_end:
                if current_start is not None and current_end is not None:
                    intervals.append(
                        TimelineInterval(
                            started_at=current_start,
                            ended_at=current_end,
                            segment_count=current_count,
                            byte_size=current_bytes,
                            retention_expires_at=current_expiry,
                        )
                    )
                current_start = start
                current_end = end
                current_count = 1
                current_bytes = segment.byte_size
                current_expiry = segment.expires_at
            else:
                current_end = max(current_end, end)
                current_count += 1
                current_bytes += segment.byte_size
                if current_expiry is None or segment.expires_at < current_expiry:
                    current_expiry = segment.expires_at
        if current_start is not None and current_end is not None:
            intervals.append(
                TimelineInterval(
                    started_at=current_start,
                    ended_at=current_end,
                    segment_count=current_count,
                    byte_size=current_bytes,
                    retention_expires_at=current_expiry,
                )
            )
        return intervals

    @staticmethod
    def _computed_gaps(
        started_at: datetime, ended_at: datetime, intervals: list[TimelineInterval]
    ) -> list[TimelineGap]:
        gaps: list[TimelineGap] = []
        cursor = _utc(started_at)
        end = _utc(ended_at)
        for interval in intervals:
            if interval.started_at > cursor:
                gaps.append(
                    TimelineGap(
                        started_at=cursor, ended_at=interval.started_at, reason="not_recorded"
                    )
                )
            cursor = max(cursor, interval.ended_at)
        if cursor < end:
            gaps.append(TimelineGap(started_at=cursor, ended_at=end, reason="not_recorded"))
        return gaps

    def _source_segments(self, job: RecordingPlaybackJob) -> list[RecordingSegment]:
        raw_ids = [item for item in (job.source_segment_ids or "").split(",") if item]
        if not raw_ids:
            return []
        ids = [uuid.UUID(item) for item in raw_ids]
        return list(
            self.session.scalars(
                select(RecordingSegment)
                .where(
                    RecordingSegment.organization_id == job.organization_id,
                    RecordingSegment.id.in_(ids),
                )
                .order_by(RecordingSegment.started_at.asc())
            )
        )

    def _edge_playback_job(self, *, device: EdgeDevice, job_id: uuid.UUID) -> RecordingPlaybackJob:
        job = self.session.scalar(
            select(RecordingPlaybackJob).where(
                RecordingPlaybackJob.id == job_id,
                RecordingPlaybackJob.organization_id == device.organization_id,
                RecordingPlaybackJob.edge_device_id == device.id,
            )
        )
        if job is None:
            raise ApiError(
                status_code=404,
                code="PLAYBACK_JOB_NOT_FOUND",
                message="The playback job was not found.",
            )
        return job

    def _edge_thumbnail(self, *, device: EdgeDevice, job_id: uuid.UUID) -> RecordingThumbnail:
        item = self.session.scalar(
            select(RecordingThumbnail).where(
                RecordingThumbnail.id == job_id,
                RecordingThumbnail.organization_id == device.organization_id,
                RecordingThumbnail.edge_device_id == device.id,
            )
        )
        if item is None:
            raise ApiError(
                status_code=404,
                code="MEDIA_JOB_NOT_FOUND",
                message="The recording media job was not found.",
            )
        return item

    def _edge_clip_export(self, *, device: EdgeDevice, job_id: uuid.UUID) -> ClipExportJob:
        item = self.session.scalar(
            select(ClipExportJob).where(
                ClipExportJob.id == job_id,
                ClipExportJob.organization_id == device.organization_id,
                ClipExportJob.edge_device_id == device.id,
            )
        )
        if item is None:
            raise ApiError(
                status_code=404,
                code="MEDIA_JOB_NOT_FOUND",
                message="The recording media job was not found.",
            )
        return item

    def _camera(self, *, organization_id: uuid.UUID, camera_id: uuid.UUID) -> Camera:
        camera = self.session.scalar(
            select(Camera).where(
                Camera.id == camera_id,
                Camera.organization_id == organization_id,
                Camera.enabled.is_(True),
                Camera.deleted_at.is_(None),
            )
        )
        if camera is None or camera.site_id is None or camera.edge_device_id is None:
            raise ApiError(
                status_code=404, code="CAMERA_NOT_FOUND", message="The camera was not found."
            )
        return camera

    @staticmethod
    def _permissions(role: UserRole) -> V2EffectivePermissions:
        can_mutate = role in {UserRole.OWNER, UserRole.ADMIN, UserRole.OPERATOR}
        return V2EffectivePermissions(
            role=role.value,
            can_view_live=True,
            can_view_recordings=True,
            can_export_clips=can_mutate,
            can_share_clips=False,
            can_search=False,
            can_manage_monitoring_agents=False,
            can_manage_incidents=can_mutate,
            can_view_runtime_telemetry=role in {UserRole.OWNER, UserRole.ADMIN},
        )

    @staticmethod
    def _playback_key(job: RecordingPlaybackJob) -> str:
        return f"{job.organization_id}/playback/{job.id}.mp4"

    @staticmethod
    def _thumbnail_key(item: RecordingThumbnail) -> str:
        return f"{item.organization_id}/thumbnails/{item.id}.jpg"

    @staticmethod
    def _clip_export_key(job: ClipExportJob) -> str:
        return f"{job.organization_id}/exports/{job.id}.mp4"

    @staticmethod
    def _clip_export_failure(value: str | None) -> str:
        if value in {
            "edge_offline",
            "source_unavailable",
            "insufficient_recording",
            "export_failed",
        }:
            return value
        return "export_failed"

    @staticmethod
    def _forbidden() -> ApiError:
        return ApiError(
            status_code=403,
            code="AUTH_FORBIDDEN",
            message="You do not have permission to perform this action.",
        )

    def _audit(
        self,
        organization_id: uuid.UUID,
        user_id: uuid.UUID,
        action: str,
        entity_type: str,
        entity_id: uuid.UUID,
    ) -> None:
        self.session.add(
            AuditLog(
                organization_id=organization_id,
                user_id=user_id,
                actor_type="user",
                action=action,
                entity_type=entity_type,
                entity_id=entity_id,
                request_id=str(uuid.uuid4()),
                ip_address=None,
                audit_metadata=None,
            )
        )


def _utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)
