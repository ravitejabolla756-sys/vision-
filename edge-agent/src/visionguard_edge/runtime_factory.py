from __future__ import annotations

from dataclasses import dataclass

from visionguard_edge.client import EdgeApiClient
from visionguard_edge.config import EdgeSettings
from visionguard_edge.config_cache import ConfigCacheStore
from visionguard_edge.credentials import CameraCredentialStore
from visionguard_edge.delivery import EventDeliveryService
from visionguard_edge.event_outbox import EventOutbox, default_outbox_path
from visionguard_edge.hardware import HardwareProfile, hardware_profile
from visionguard_edge.identity import DeviceIdentity
from visionguard_edge.multi_camera import MultiCameraEdgeRuntime
from visionguard_edge.recording.catalog import RecordingCatalogue
from visionguard_edge.recording.media_worker import RecordingMediaWorker
from visionguard_edge.recording.playback import EdgePlaybackPackager
from visionguard_edge.recording.recorder import FFmpegSegmentRecorder
from visionguard_edge.recording.retention import RecordingRetention
from visionguard_edge.recording.supervisor import RecordingSupervisor
from visionguard_edge.recording.sync import RecordingMetadataSync
from visionguard_edge.resources import BoundedMediaStore
from visionguard_edge.scheduling import LatestFrameInferenceScheduler
from visionguard_edge.streams import build_default_stream_manager


class ProductionRuntimeConfigurationError(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class ProductionRuntimeBundle:
    runtime: MultiCameraEdgeRuntime
    profile: HardwareProfile
    max_streams: int
    inference_workers: int
    per_model_concurrency: int
    media_worker: RecordingMediaWorker | None = None


def build_production_runtime(
    *,
    settings: EdgeSettings,
    identity: DeviceIdentity,
    client: EdgeApiClient,
    config_cache: ConfigCacheStore,
    credential_store: CameraCredentialStore,
) -> ProductionRuntimeBundle:
    try:
        profile = hardware_profile(settings.hardware_profile)
    except ValueError as exc:
        raise ProductionRuntimeConfigurationError(str(exc)) from exc
    if not profile.production_supported:
        raise ProductionRuntimeConfigurationError(
            "The selected hardware profile is a documented future path only."
        )
    max_streams = min(profile.max_streams, settings.rtsp_max_concurrent_streams)
    capture_fps = min(profile.capture_fps, settings.rtsp_sample_fps)
    requested_inference_fps = (
        settings.nvidia_target_inference_fps
        if settings.detector_provider == "nvidia_deepstream"
        else settings.ai_inference_fps
    )
    inference_fps = min(profile.inference_fps, requested_inference_fps)
    workers = settings.inference_worker_count or profile.inference_workers
    per_model = settings.per_model_max_concurrency or profile.per_model_concurrency
    frame_bytes = settings.max_frame_buffer_bytes or profile.max_frame_buffer_bytes

    outbox = EventOutbox(
        settings.outbox_path or default_outbox_path(),
        max_pending_events=settings.max_pending_events,
        max_storage_bytes=settings.max_outbox_bytes,
    )
    media_store = BoundedMediaStore(
        outbox.path.parent / "media",
        max_storage_bytes=settings.max_media_bytes,
        max_files=settings.max_media_files,
        min_free_disk_bytes=settings.min_free_disk_bytes,
    )
    media_store.prune_orphans(outbox.referenced_media_paths())
    manager = build_default_stream_manager(
        identity=identity,
        client=client,
        config_cache=config_cache,
        credential_store=credential_store,
        ffmpeg_path=settings.ffmpeg_path,
        ffprobe_path=settings.ffprobe_path,
        probe_timeout_seconds=settings.rtsp_probe_timeout_seconds,
        read_timeout_seconds=settings.rtsp_read_timeout_seconds,
        sample_fps=capture_fps,
        max_streams=max_streams,
        backoff_base_seconds=settings.rtsp_backoff_base_seconds,
        backoff_max_seconds=settings.rtsp_backoff_max_seconds,
        event_outbox=outbox,
        media_store=media_store,
    )
    scheduler = LatestFrameInferenceScheduler(
        worker_count=workers,
        per_model_concurrency=per_model,
        inference_fps=inference_fps,
        max_frame_age_ms=settings.ai_max_frame_age_ms,
        max_pending_cameras=max_streams,
        max_buffer_bytes=frame_bytes,
    )
    delivery = EventDeliveryService(
        identity=identity,
        client=client,
        outbox=outbox,
        media_store=media_store,
        batch_size=settings.event_delivery_batch_size,
        sent_retention_seconds=settings.sent_event_retention_seconds,
    )
    recording: RecordingSupervisor | None = None
    media_worker: RecordingMediaWorker | None = None
    if settings.recording_enabled:
        recording_root = settings.recording_root or outbox.path.parent / "recordings"
        catalogue_path = (
            settings.recording_catalogue_path or outbox.path.parent / "recording-catalogue.sqlite3"
        )
        catalogue = RecordingCatalogue(catalogue_path)
        recorder = FFmpegSegmentRecorder(
            root=recording_root,
            catalogue=catalogue,
            ffmpeg_path=settings.ffmpeg_path,
            ffprobe_path=settings.ffprobe_path,
            shutdown_timeout_seconds=settings.shutdown_timeout_seconds,
        )
        retention = RecordingRetention(
            root=recorder.root,
            catalogue=catalogue,
            reserve_bytes=settings.recording_storage_reserve_bytes,
            batch_size=settings.recording_retention_batch_size,
        )
        recording = RecordingSupervisor(
            config_cache=config_cache,
            credential_store=credential_store,
            catalogue=catalogue,
            recorder=recorder,
            retention=retention,
            sync=RecordingMetadataSync(
                identity=identity,
                client=client,
                catalogue=catalogue,
                batch_size=settings.recording_sync_batch_size,
            ),
            max_cameras=min(max_streams, settings.recording_max_concurrent_cameras),
            retry_base_seconds=settings.recording_retry_base_seconds,
            retry_max_seconds=settings.recording_retry_max_seconds,
            shutdown_timeout_seconds=settings.shutdown_timeout_seconds,
        )
        if settings.recording_media_worker_enabled:
            media_worker = RecordingMediaWorker(
                identity=identity,
                client=client,
                packager=EdgePlaybackPackager(
                    root=recorder.root,
                    work_root=settings.recording_media_work_root
                    or recorder.root.parent / "recording-media-work",
                    ffmpeg_path=settings.ffmpeg_path,
                    ffprobe_path=settings.ffprobe_path,
                ),
                poll_interval_seconds=settings.recording_media_job_poll_interval_seconds,
                max_jobs_per_poll=settings.recording_media_job_batch_size,
                retry_base_seconds=settings.recording_retry_base_seconds,
                retry_max_seconds=settings.recording_retry_max_seconds,
            )
    runtime = MultiCameraEdgeRuntime(
        manager=manager,
        scheduler=scheduler,
        delivery=delivery,
        recording=recording,
        max_streams=max_streams,
        capture_fps=capture_fps,
        reconcile_interval_seconds=settings.stream_reconcile_interval_seconds,
        health_interval_seconds=settings.health_report_interval_seconds,
        heartbeat_interval_seconds=identity.heartbeat_interval_seconds,
        delivery_interval_seconds=settings.event_delivery_interval_seconds,
        shutdown_timeout_seconds=settings.shutdown_timeout_seconds,
    )
    return ProductionRuntimeBundle(runtime, profile, max_streams, workers, per_model, media_worker)
