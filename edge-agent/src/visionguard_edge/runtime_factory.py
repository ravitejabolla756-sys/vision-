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
    inference_fps = min(profile.inference_fps, settings.ai_inference_fps)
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
    runtime = MultiCameraEdgeRuntime(
        manager=manager,
        scheduler=scheduler,
        delivery=delivery,
        max_streams=max_streams,
        capture_fps=capture_fps,
        reconcile_interval_seconds=settings.stream_reconcile_interval_seconds,
        health_interval_seconds=settings.health_report_interval_seconds,
        heartbeat_interval_seconds=identity.heartbeat_interval_seconds,
        delivery_interval_seconds=settings.event_delivery_interval_seconds,
        shutdown_timeout_seconds=settings.shutdown_timeout_seconds,
    )
    return ProductionRuntimeBundle(runtime, profile, max_streams, workers, per_model)
