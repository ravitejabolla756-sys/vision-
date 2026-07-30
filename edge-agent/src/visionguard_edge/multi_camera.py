from __future__ import annotations

import threading
import time
import uuid
from dataclasses import asdict, dataclass
from typing import Any

from visionguard_edge.delivery import EventDeliveryService
from visionguard_edge.recording.supervisor import RecordingSupervisor
from visionguard_edge.scheduling import LatestFrameInferenceScheduler, ScheduledFrame
from visionguard_edge.streams import CameraStreamManager, CameraWorkSpec


@dataclass(frozen=True, slots=True)
class RuntimeSnapshot:
    uptime_seconds: float
    configured_cameras: int
    active_capture_threads: int
    leaked_capture_threads: int
    reports_sent: int
    heartbeats_sent: int
    delivery_failures: int
    supervisor_failures: int
    scheduler: dict[str, Any]
    streams: dict[str, object]
    outbox_depth: int


@dataclass(slots=True)
class _CameraWorker:
    spec: CameraWorkSpec
    stop_event: threading.Event
    thread: threading.Thread


class MultiCameraEdgeRuntime:
    """Supervises isolated RTSP capture workers and shared bounded inference."""

    def __init__(
        self,
        *,
        manager: CameraStreamManager,
        scheduler: LatestFrameInferenceScheduler,
        delivery: EventDeliveryService,
        max_streams: int,
        capture_fps: float,
        reconcile_interval_seconds: float,
        health_interval_seconds: float,
        heartbeat_interval_seconds: float,
        delivery_interval_seconds: float,
        shutdown_timeout_seconds: float,
        recording: RecordingSupervisor | None = None,
        clock: Any = time.monotonic,
    ) -> None:
        if max_streams < 1 or capture_fps <= 0:
            raise ValueError("Runtime stream and FPS limits must be positive.")
        self.manager = manager
        self.scheduler = scheduler
        self.delivery = delivery
        self.recording = recording
        self.max_streams = max_streams
        self.capture_interval = 1.0 / capture_fps
        self.reconcile_interval_seconds = reconcile_interval_seconds
        self.health_interval_seconds = health_interval_seconds
        self.heartbeat_interval_seconds = heartbeat_interval_seconds
        self.delivery_interval_seconds = delivery_interval_seconds
        self.shutdown_timeout_seconds = shutdown_timeout_seconds
        self.clock = clock
        self._stop = threading.Event()
        self._lock = threading.Lock()
        self._workers: dict[uuid.UUID, _CameraWorker] = {}
        self._reports: dict[uuid.UUID, dict[str, object]] = {}
        self._started_at = 0.0
        self._reports_sent = 0
        self._heartbeats_sent = 0
        self._delivery_failures = 0
        self._supervisor_failures = 0
        self._leaked_capture_threads = 0
        self._config_revision: int | None = None

    def run(self, *, duration_seconds: float | None = None) -> RuntimeSnapshot:
        if duration_seconds is not None and duration_seconds <= 0:
            raise ValueError("Runtime duration must be positive.")
        self._started_at = self.clock()
        self.scheduler.start(self._process_frame)
        next_reconcile = self._started_at
        next_health = self._started_at
        next_heartbeat = self._started_at
        next_delivery = self._started_at
        try:
            while not self._stop.is_set():
                now = self.clock()
                if duration_seconds is not None and now - self._started_at >= duration_seconds:
                    break
                if now >= next_reconcile:
                    try:
                        self._reconcile_workers()
                    except Exception:
                        self._supervisor_failures += 1
                    next_reconcile = now + self.reconcile_interval_seconds
                if now >= next_health:
                    self._flush_health()
                    next_health = now + self.health_interval_seconds
                if now >= next_heartbeat:
                    self._flush_heartbeat()
                    next_heartbeat = now + self.heartbeat_interval_seconds
                if now >= next_delivery:
                    self._flush_delivery()
                    next_delivery = now + self.delivery_interval_seconds
                self._stop.wait(0.25)
        finally:
            self.shutdown()
        return self.snapshot()

    def request_stop(self) -> None:
        self._stop.set()

    def shutdown(self) -> None:
        self._stop.set()
        with self._lock:
            workers = list(self._workers.values())
            self._workers.clear()
        for worker in workers:
            worker.stop_event.set()
            self.manager.stop_camera(worker.spec.camera_id)
        deadline = time.monotonic() + self.shutdown_timeout_seconds
        for worker in workers:
            worker.thread.join(timeout=max(0.0, deadline - time.monotonic()))
        self._leaked_capture_threads += sum(worker.thread.is_alive() for worker in workers)
        self.scheduler.stop(drain=False, timeout_seconds=self.shutdown_timeout_seconds)
        if self.recording is not None:
            self.recording.shutdown()
        self.manager.shutdown()
        self._flush_delivery()

    def snapshot(self) -> RuntimeSnapshot:
        with self._lock:
            active_threads = sum(item.thread.is_alive() for item in self._workers.values())
        scheduler = asdict(self.scheduler.snapshot())
        configured = len(self.manager.configured_work())
        return RuntimeSnapshot(
            uptime_seconds=max(0.0, self.clock() - self._started_at),
            configured_cameras=configured,
            active_capture_threads=active_threads,
            leaked_capture_threads=self._leaked_capture_threads,
            reports_sent=self._reports_sent,
            heartbeats_sent=self._heartbeats_sent,
            delivery_failures=self._delivery_failures,
            supervisor_failures=self._supervisor_failures,
            scheduler=scheduler,
            streams=self.manager.session_snapshot(),
            outbox_depth=self.manager.event_outbox.count_pending(),
        )

    def _reconcile_workers(self) -> None:
        self.manager.sync_config()
        if self.recording is not None:
            self.recording.reconcile()
        cached = self.manager.config_cache.load()
        revision = None if cached is None else cached.config_revision
        if self._config_revision is not None and revision != self._config_revision:
            self._stop_all_workers()
        self._config_revision = revision
        selected = {
            item.camera_id: item for item in self.manager.configured_work()[: self.max_streams]
        }
        with self._lock:
            current = set(self._workers)
        for camera_id in current - set(selected):
            self._stop_worker(camera_id)
        for camera_id, spec in selected.items():
            with self._lock:
                worker = self._workers.get(camera_id)
            if worker is None:
                self._start_worker(spec)
            elif not worker.thread.is_alive() or worker.spec != spec:
                self._stop_worker(camera_id)
                self._start_worker(spec)
        overflow = self.manager.configured_work()[self.max_streams :]
        with self._lock:
            for spec in overflow:
                self._reports[spec.camera_id] = self.manager.build_health_report(
                    spec.camera_id, "degraded", "stream_limit_exceeded"
                )

    def _start_worker(self, spec: CameraWorkSpec) -> None:
        stop_event = threading.Event()
        thread = threading.Thread(
            target=self._capture_loop,
            args=(spec, stop_event),
            name=f"visionguard-capture-{str(spec.camera_id)[:8]}",
            daemon=False,
        )
        worker = _CameraWorker(spec=spec, stop_event=stop_event, thread=thread)
        with self._lock:
            self._workers[spec.camera_id] = worker
        thread.start()

    def _stop_worker(self, camera_id: uuid.UUID) -> None:
        with self._lock:
            worker = self._workers.pop(camera_id, None)
        if worker is None:
            return
        worker.stop_event.set()
        self.manager.stop_camera(camera_id)
        worker.thread.join(timeout=self.shutdown_timeout_seconds)
        if worker.thread.is_alive():
            self._leaked_capture_threads += 1

    def _stop_all_workers(self) -> None:
        with self._lock:
            camera_ids = list(self._workers)
        for camera_id in camera_ids:
            self._stop_worker(camera_id)

    def _capture_loop(self, spec: CameraWorkSpec, stop_event: threading.Event) -> None:
        while not self._stop.is_set() and not stop_event.is_set():
            started = self.clock()
            try:
                report, frame = self.manager.capture_camera_once(spec.camera_id)
            except Exception:
                report = self.manager.build_health_report(
                    spec.camera_id, "degraded", "stream_worker_failed"
                )
                frame = None
            with self._lock:
                self._reports[spec.camera_id] = report
            if frame is not None:
                self.scheduler.submit(
                    camera_id=spec.camera_id,
                    frame=frame,
                    priority=spec.priority,
                    model_key=spec.model_key,
                    target_inference_fps=spec.target_inference_fps,
                )
            remaining = self.capture_interval - (self.clock() - started)
            if remaining > 0:
                stop_event.wait(remaining)

    def _process_frame(self, scheduled: ScheduledFrame) -> None:
        self.manager.process_scheduled_frame(scheduled.camera_id, scheduled.frame)

    def _flush_health(self) -> None:
        with self._lock:
            reports = list(self._reports.values())
            self._reports.clear()
        if self.recording is not None:
            telemetry = self.recording.telemetry()
            camera_recording = telemetry.get("cameras", {})
            if isinstance(camera_recording, dict):
                for report in reports:
                    camera_id = str(report.get("camera_id", ""))
                    recording = camera_recording.get(camera_id)
                    if isinstance(recording, dict):
                        safe_metadata = report.setdefault("safe_metadata", {})
                        if isinstance(safe_metadata, dict):
                            safe_metadata["recording"] = recording
        self._reports_sent += self.manager.submit_health(reports)

    def _flush_heartbeat(self) -> None:
        queue_depth = self.manager.event_outbox.count_pending()
        stream_state = self.manager.session_snapshot()
        resource_drops = stream_state.get("resource_drops", 0)
        has_resource_drops = isinstance(resource_drops, (int, float)) and resource_drops > 0
        health_status = (
            "degraded"
            if queue_depth > 0 or self._supervisor_failures > 0 or has_resource_drops
            else "healthy"
        )
        if self.manager.submit_runtime_heartbeat(
            uptime_seconds=int(max(0.0, self.clock() - self._started_at)),
            queue_depth=queue_depth,
            health_status=health_status,
        ):
            self._heartbeats_sent += 1

    def _flush_delivery(self) -> None:
        try:
            result = self.delivery.flush()
            self._delivery_failures += result.failed
        except Exception:
            self._delivery_failures += 1
