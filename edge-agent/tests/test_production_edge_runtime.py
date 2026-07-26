from __future__ import annotations

import threading
import time
import uuid
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from pydantic import SecretStr, ValidationError

from visionguard_edge.client import EdgeTemporaryError, EventIngestResult
from visionguard_edge.config import EdgeSettings
from visionguard_edge.delivery import EventDeliveryService
from visionguard_edge.event_outbox import EventOutbox, EventOutboxCapacityError
from visionguard_edge.hardware import (
    HardwareProfileName,
    hardware_profile,
    hardware_profiles,
    resolve_execution_providers,
)
from visionguard_edge.identity import DeviceIdentity
from visionguard_edge.logging import BoundedRepeatFilter, redact_log_message
from visionguard_edge.multi_camera import MultiCameraEdgeRuntime
from visionguard_edge.resources import BoundedMediaStore
from visionguard_edge.rtsp import LocalFrame
from visionguard_edge.scheduling import LatestFrameInferenceScheduler, ScheduledFrame
from visionguard_edge.soak import SoakConfigurationError, SoakOptions
from visionguard_edge.streams import CameraWorkSpec


def _frame(camera_id: uuid.UUID, sequence: int, *, captured: float | None = None) -> LocalFrame:
    return LocalFrame(
        camera_id=camera_id,
        sequence=sequence,
        captured_monotonic=time.monotonic() if captured is None else captured,
        captured_utc=1_000.0 + sequence,
        width=2,
        height=2,
        pixel_format="rgb24",
        buffer=bytes([sequence % 255]) * 12,
    )


def _identity() -> DeviceIdentity:
    return DeviceIdentity(
        device_id="device-1",
        credential=SecretStr("device-1.secret"),
        heartbeat_interval_seconds=30,
    )


def test_hardware_profiles_are_gpu_optional_and_tensorrt_is_future_only() -> None:
    profiles = {item.name: item for item in hardware_profiles()}

    assert profiles[HardwareProfileName.CPU_DEVELOPMENT].provider_priority == (
        "CPUExecutionProvider",
    )
    assert profiles[HardwareProfileName.NVIDIA_CUDA].provider_priority[-1] == (
        "CPUExecutionProvider"
    )
    assert profiles[HardwareProfileName.NVIDIA_TENSORRT_FUTURE].production_supported is False
    assert all(item.batch_inference_enabled is False for item in profiles.values())


def test_provider_resolution_uses_explicit_fallback_policy() -> None:
    profile = hardware_profile(HardwareProfileName.NVIDIA_CUDA)
    resolution = resolve_execution_providers(profile, ["CPUExecutionProvider"], allow_fallback=True)

    assert resolution.primary == "CPUExecutionProvider"
    assert resolution.fallback_used is True
    with pytest.raises(RuntimeError, match="fallback is disabled"):
        resolve_execution_providers(profile, ["CPUExecutionProvider"], allow_fallback=False)


def test_scheduler_keeps_latest_frame_and_never_overlaps_one_camera() -> None:
    camera_id = uuid.uuid4()
    first_started = threading.Event()
    release = threading.Event()
    processed: list[int] = []
    active = 0
    maximum_active = 0
    lock = threading.Lock()

    def processor(item: ScheduledFrame) -> None:
        nonlocal active, maximum_active
        with lock:
            active += 1
            maximum_active = max(maximum_active, active)
        if item.frame.sequence == 1:
            first_started.set()
            assert release.wait(2)
        processed.append(item.frame.sequence)
        with lock:
            active -= 1

    scheduler = LatestFrameInferenceScheduler(
        worker_count=2,
        per_model_concurrency=2,
        inference_fps=100,
        max_frame_age_ms=10_000,
        max_pending_cameras=2,
        max_buffer_bytes=1024,
    )
    scheduler.start(processor)
    assert scheduler.submit(
        camera_id=camera_id, frame=_frame(camera_id, 1), priority=1, model_key="m"
    )
    assert first_started.wait(2)
    assert scheduler.submit(
        camera_id=camera_id, frame=_frame(camera_id, 2), priority=1, model_key="m"
    )
    assert scheduler.submit(
        camera_id=camera_id, frame=_frame(camera_id, 3), priority=1, model_key="m"
    )
    release.set()
    assert scheduler.stop(drain=True, timeout_seconds=3)

    assert processed == [1, 3]
    assert maximum_active == 1
    assert scheduler.snapshot().dropped_overwritten_frames == 1


def test_scheduler_drops_stale_capacity_and_isolates_processor_failure() -> None:
    first = uuid.uuid4()
    second = uuid.uuid4()
    completed = threading.Event()

    def processor(item: ScheduledFrame) -> None:
        if item.camera_id == first:
            raise RuntimeError("isolated")
        completed.set()

    scheduler = LatestFrameInferenceScheduler(
        worker_count=1,
        per_model_concurrency=1,
        inference_fps=100,
        max_frame_age_ms=10,
        max_pending_cameras=1,
        max_buffer_bytes=12,
    )
    scheduler.start(processor)
    assert not scheduler.submit(
        camera_id=first,
        frame=_frame(first, 1, captured=time.monotonic() - 1),
        priority=1,
        model_key="m",
    )
    assert scheduler.submit(camera_id=first, frame=_frame(first, 2), priority=1, model_key="m")
    time.sleep(0.05)
    assert scheduler.submit(camera_id=second, frame=_frame(second, 3), priority=1, model_key="m")
    assert completed.wait(2)
    assert scheduler.stop(drain=True, timeout_seconds=2)
    assert scheduler.snapshot().inference_failures == 1
    assert scheduler.snapshot().dropped_stale_frames == 1


class _DeliveryClient:
    def __init__(self) -> None:
        self.ingest_calls = 0
        self.upload_calls = 0
        self.fail_upload_once = True

    def ingest_event(
        self, _identity: DeviceIdentity, *, payload: dict[str, Any]
    ) -> EventIngestResult:
        self.ingest_calls += 1
        return EventIngestResult(
            ingestion_status="accepted",
            event={"id": "cloud-event-1", "edge_event_id": payload["edge_event_id"]},
        )

    def create_media_upload(self, *_args: object, **_kwargs: object) -> SimpleNamespace:
        return SimpleNamespace(id="media-1", upload_url="https://storage.invalid/upload")

    def upload_media_file(self, **_kwargs: object) -> None:
        self.upload_calls += 1
        if self.fail_upload_once:
            self.fail_upload_once = False
            raise EdgeTemporaryError("offline")

    def complete_media_upload(self, *_args: object, **_kwargs: object) -> None:
        return None


def test_offline_delivery_resumes_without_duplicate_event_ingestion(tmp_path: Path) -> None:
    outbox = EventOutbox(tmp_path / "outbox.sqlite3")
    media = BoundedMediaStore(
        tmp_path / "media",
        max_storage_bytes=1024 * 1024,
        max_files=10,
        min_free_disk_bytes=0,
    )
    snapshot = media.root / "evidence.jpg"
    snapshot.write_bytes(b"jpeg")
    outbox.enqueue(
        edge_event_id="edge-1",
        payload={"edge_event_id": "edge-1", "camera_id": "camera-1"},
        snapshot_path=str(snapshot),
    )
    client = _DeliveryClient()
    delivery = EventDeliveryService(
        identity=_identity(),
        client=client,  # type: ignore[arg-type]
        outbox=outbox,
        media_store=media,
        sent_retention_seconds=3600,
    )

    first = delivery.flush()
    staged = outbox.pending()[0]
    second = delivery.flush()

    assert first.failed == 1
    assert staged.cloud_event_id == "cloud-event-1"
    assert second.sent == 1
    assert client.ingest_calls == 1
    assert client.upload_calls == 2
    assert outbox.count_pending() == 0
    assert not snapshot.exists()


def test_outbox_capacity_deduplicates_before_rejecting(tmp_path: Path) -> None:
    outbox = EventOutbox(tmp_path / "outbox.sqlite3", max_pending_events=1)
    assert outbox.enqueue(edge_event_id="edge-1", payload={"edge_event_id": "edge-1"})
    assert not outbox.enqueue(edge_event_id="edge-1", payload={"edge_event_id": "edge-1"})
    with pytest.raises(EventOutboxCapacityError):
        outbox.enqueue(edge_event_id="edge-2", payload={"edge_event_id": "edge-2"})


def test_media_store_uses_safe_bounded_snapshot_names(tmp_path: Path) -> None:
    store = BoundedMediaStore(
        tmp_path / "media",
        max_storage_bytes=1024 * 1024,
        max_files=1,
        min_free_disk_bytes=0,
    )
    camera_id = uuid.uuid4()
    path = store.write_snapshot(edge_event_id="det:camera:fall:1", frame=_frame(camera_id, 1))

    assert path.parent == store.root
    assert ":" not in path.name
    assert store.stats().file_count == 1


def test_logs_redact_rtsp_credentials_and_bound_repeated_bursts() -> None:
    message = redact_log_message(
        "connect rtsp://admin:secret@camera.local/live password=hidden token=private"
    )
    record = SimpleNamespace(getMessage=lambda: "same")
    repeat_filter = BoundedRepeatFilter(window_seconds=60, max_repeats=2)

    assert "secret" not in message
    assert "hidden" not in message
    assert "private" not in message
    assert [repeat_filter.filter(record) for _ in range(3)] == [True, True, False]  # type: ignore[arg-type]


def test_production_requires_model_checksum_but_development_does_not(tmp_path: Path) -> None:
    model = tmp_path / "model.onnx"
    model.write_bytes(b"model")
    EdgeSettings(
        EDGE_AGENT_ENV="development",
        EDGE_AGENT_AI_ENABLED=True,
        EDGE_AGENT_AI_MODEL_PATH=model,
    )
    with pytest.raises(ValidationError, match="expected SHA-256"):
        EdgeSettings(
            EDGE_AGENT_ENV="production",
            EDGE_AGENT_AI_MODEL_SHA256="",
            EDGE_AGENT_AI_ENABLED=True,
            EDGE_AGENT_AI_MODEL_PATH=model,
        )


def test_soak_is_explicit_and_limited_to_supported_camera_counts(tmp_path: Path) -> None:
    options = SoakOptions(camera_count=4, duration_seconds=1, output_path=tmp_path / "soak.json")
    assert options.camera_count == 4
    with pytest.raises(SoakConfigurationError):
        SoakOptions(camera_count=2, duration_seconds=1, output_path=tmp_path / "bad.json")


class _RuntimeManager:
    def __init__(self) -> None:
        self.camera_ids = [uuid.uuid4(), uuid.uuid4()]
        self.config_cache = SimpleNamespace(load=lambda: SimpleNamespace(config_revision=1))
        self.event_outbox = SimpleNamespace(count_pending=lambda: 0)
        self.processed: list[uuid.UUID] = []
        self.stopped: set[uuid.UUID] = set()
        self.sequence = 0

    def submit_runtime_heartbeat(self, **_kwargs: object) -> bool:
        return True

    def sync_config(self) -> bool:
        return False

    def configured_work(self) -> list[CameraWorkSpec]:
        return [CameraWorkSpec(item, 10, "shared") for item in self.camera_ids]

    def capture_camera_once(
        self, camera_id: uuid.UUID
    ) -> tuple[dict[str, object], LocalFrame | None]:
        if camera_id == self.camera_ids[0]:
            time.sleep(0.08)
        self.sequence += 1
        return {"camera_id": str(camera_id), "status": "online"}, _frame(camera_id, self.sequence)

    def process_scheduled_frame(self, camera_id: uuid.UUID, _frame: LocalFrame) -> None:
        self.processed.append(camera_id)

    def submit_health(self, reports: list[dict[str, object]]) -> int:
        return len(reports)

    def stop_camera(self, camera_id: uuid.UUID) -> None:
        self.stopped.add(camera_id)

    def shutdown(self) -> None:
        self.stopped.update(self.camera_ids)

    def session_snapshot(self) -> dict[str, object]:
        return {"active_streams": 0, "reconnects": 0, "ffmpeg_processes": 0}


class _RuntimeDelivery:
    def flush(self) -> SimpleNamespace:
        raise EdgeTemporaryError("cloud offline")


def test_multicamera_runtime_isolates_capture_and_cleans_up_workers() -> None:
    manager = _RuntimeManager()
    scheduler = LatestFrameInferenceScheduler(
        worker_count=2,
        per_model_concurrency=2,
        inference_fps=100,
        max_frame_age_ms=10_000,
        max_pending_cameras=2,
        max_buffer_bytes=1024,
    )
    runtime = MultiCameraEdgeRuntime(
        manager=manager,  # type: ignore[arg-type]
        scheduler=scheduler,
        delivery=_RuntimeDelivery(),  # type: ignore[arg-type]
        max_streams=2,
        capture_fps=50,
        reconcile_interval_seconds=1,
        health_interval_seconds=0.05,
        heartbeat_interval_seconds=0.05,
        delivery_interval_seconds=0.05,
        shutdown_timeout_seconds=2,
    )

    snapshot = runtime.run(duration_seconds=0.3)

    assert set(manager.processed) == set(manager.camera_ids)
    assert manager.stopped == set(manager.camera_ids)
    assert snapshot.active_capture_threads == 0
    assert snapshot.leaked_capture_threads == 0
    assert snapshot.delivery_failures > 0


def test_production_cuda_profile_requires_gpu_memory_budget() -> None:
    with pytest.raises(ValidationError, match="GPU memory limit"):
        EdgeSettings(
            EDGE_AGENT_ENV="production",
            EDGE_AGENT_HARDWARE_PROFILE="nvidia-cuda",
            EDGE_AGENT_ONNX_GPU_MEMORY_LIMIT_BYTES=None,
        )
