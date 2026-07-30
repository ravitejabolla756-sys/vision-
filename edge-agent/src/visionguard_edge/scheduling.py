from __future__ import annotations

import threading
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass

from visionguard_edge.rtsp import LocalFrame


@dataclass(frozen=True, slots=True)
class ScheduledFrame:
    camera_id: uuid.UUID
    frame: LocalFrame
    priority: int
    model_key: str
    submitted_at: float
    target_inference_fps: float | None = None


@dataclass(frozen=True, slots=True)
class SchedulerSnapshot:
    submitted_frames: int
    processed_frames: int
    dropped_overwritten_frames: int
    dropped_stale_frames: int
    dropped_capacity_frames: int
    dropped_shutdown_frames: int
    inference_failures: int
    pending_cameras: int
    busy_cameras: int
    buffered_bytes: int
    average_inference_latency_ms: float | None
    maximum_inference_latency_ms: float | None
    average_event_latency_ms: float | None


FrameProcessor = Callable[[ScheduledFrame], None]


class LatestFrameInferenceScheduler:
    """Bounded, latest-frame scheduler with per-camera and per-model isolation."""

    def __init__(
        self,
        *,
        worker_count: int,
        per_model_concurrency: int,
        inference_fps: float,
        max_frame_age_ms: float,
        max_pending_cameras: int,
        max_buffer_bytes: int,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if worker_count < 1 or per_model_concurrency < 1:
            raise ValueError("Inference worker and model concurrency limits must be positive.")
        if inference_fps <= 0 or max_frame_age_ms <= 0:
            raise ValueError("Inference FPS and maximum frame age must be positive.")
        if max_pending_cameras < 1 or max_buffer_bytes < 1:
            raise ValueError("Scheduler capacity limits must be positive.")
        self.worker_count = worker_count
        self.per_model_concurrency = per_model_concurrency
        self.inference_interval = 1.0 / inference_fps
        self.max_frame_age_seconds = max_frame_age_ms / 1000.0
        self.max_pending_cameras = max_pending_cameras
        self.max_buffer_bytes = max_buffer_bytes
        self.clock = clock

        self._condition = threading.Condition()
        self._pending: dict[uuid.UUID, ScheduledFrame] = {}
        self._busy: set[uuid.UUID] = set()
        self._last_started: dict[uuid.UUID, float] = {}
        self._model_limits: dict[str, threading.BoundedSemaphore] = {}
        self._workers: list[threading.Thread] = []
        self._processor: FrameProcessor | None = None
        self._running = False
        self._stopping = False
        self._drain = False
        self._buffered_bytes = 0

        self._submitted = 0
        self._processed = 0
        self._dropped_overwritten = 0
        self._dropped_stale = 0
        self._dropped_capacity = 0
        self._dropped_shutdown = 0
        self._failures = 0
        self._inference_total_ms = 0.0
        self._inference_max_ms = 0.0
        self._event_latency_total_ms = 0.0

    def start(self, processor: FrameProcessor) -> None:
        with self._condition:
            if self._running:
                raise RuntimeError("The inference scheduler is already running.")
            self._processor = processor
            self._running = True
            self._stopping = False
            self._drain = False
            self._workers = [
                threading.Thread(
                    target=self._worker,
                    name=f"visionguard-inference-{index + 1}",
                    daemon=False,
                )
                for index in range(self.worker_count)
            ]
        for worker in self._workers:
            worker.start()

    def submit(
        self,
        *,
        camera_id: uuid.UUID,
        frame: LocalFrame,
        priority: int,
        model_key: str,
        target_inference_fps: float | None = None,
    ) -> bool:
        if target_inference_fps is not None and target_inference_fps <= 0:
            raise ValueError("Per-camera inference FPS must be positive.")
        now = self.clock()
        size = len(frame.buffer)
        with self._condition:
            if not self._running or self._stopping:
                self._dropped_shutdown += 1
                return False
            self._submitted += 1
            if now - frame.captured_monotonic > self.max_frame_age_seconds:
                self._dropped_stale += 1
                return False
            previous = self._pending.get(camera_id)
            previous_size = 0 if previous is None else len(previous.frame.buffer)
            known_cameras = set(self._pending) | self._busy
            if camera_id not in known_cameras and len(known_cameras) >= self.max_pending_cameras:
                self._dropped_capacity += 1
                return False
            projected_bytes = self._buffered_bytes - previous_size + size
            if projected_bytes > self.max_buffer_bytes:
                self._dropped_capacity += 1
                return False
            if previous is not None:
                self._dropped_overwritten += 1
            self._pending[camera_id] = ScheduledFrame(
                camera_id=camera_id,
                frame=frame,
                priority=priority,
                model_key=model_key,
                submitted_at=now,
                target_inference_fps=target_inference_fps,
            )
            self._buffered_bytes = projected_bytes
            self._condition.notify()
            return True

    def stop(self, *, drain: bool, timeout_seconds: float) -> bool:
        with self._condition:
            if not self._running:
                return True
            self._stopping = True
            self._drain = drain
            if not drain:
                self._dropped_shutdown += len(self._pending)
                self._buffered_bytes -= sum(
                    len(item.frame.buffer) for item in self._pending.values()
                )
                self._pending.clear()
            self._condition.notify_all()
        deadline = time.monotonic() + max(0.0, timeout_seconds)
        for worker in self._workers:
            worker.join(timeout=max(0.0, deadline - time.monotonic()))
        stopped = all(not worker.is_alive() for worker in self._workers)
        with self._condition:
            if stopped:
                self._running = False
                self._workers.clear()
        return stopped

    def snapshot(self) -> SchedulerSnapshot:
        with self._condition:
            average_inference = (
                None if self._processed == 0 else self._inference_total_ms / self._processed
            )
            average_event = (
                None if self._processed == 0 else self._event_latency_total_ms / self._processed
            )
            return SchedulerSnapshot(
                submitted_frames=self._submitted,
                processed_frames=self._processed,
                dropped_overwritten_frames=self._dropped_overwritten,
                dropped_stale_frames=self._dropped_stale,
                dropped_capacity_frames=self._dropped_capacity,
                dropped_shutdown_frames=self._dropped_shutdown,
                inference_failures=self._failures,
                pending_cameras=len(self._pending),
                busy_cameras=len(self._busy),
                buffered_bytes=self._buffered_bytes,
                average_inference_latency_ms=average_inference,
                maximum_inference_latency_ms=(
                    None if self._processed == 0 else self._inference_max_ms
                ),
                average_event_latency_ms=average_event,
            )

    def _worker(self) -> None:
        while True:
            scheduled = self._take_next()
            if scheduled is None:
                return
            model_limit = self._model_limit(scheduled.model_key)
            started = time.perf_counter()
            failed = False
            try:
                with model_limit:
                    processor = self._processor
                    if processor is None:
                        raise RuntimeError("The inference processor is unavailable.")
                    processor(scheduled)
            except Exception:
                failed = True
            duration_ms = (time.perf_counter() - started) * 1000.0
            completed_at = self.clock()
            event_latency_ms = max(
                0.0,
                (completed_at - scheduled.frame.captured_monotonic) * 1000.0,
            )
            with self._condition:
                self._busy.discard(scheduled.camera_id)
                self._buffered_bytes = max(
                    0,
                    self._buffered_bytes - len(scheduled.frame.buffer),
                )
                self._processed += 1
                if failed:
                    self._failures += 1
                self._inference_total_ms += duration_ms
                self._inference_max_ms = max(self._inference_max_ms, duration_ms)
                self._event_latency_total_ms += event_latency_ms
                self._condition.notify_all()

    def _take_next(self) -> ScheduledFrame | None:
        with self._condition:
            while True:
                if self._stopping and (not self._drain or not self._pending):
                    return None
                now = self.clock()
                self._drop_stale_pending(now)
                eligible: list[ScheduledFrame] = []
                next_due: float | None = None
                for camera_id, item in self._pending.items():
                    if camera_id in self._busy:
                        continue
                    interval = (
                        self.inference_interval
                        if item.target_inference_fps is None
                        else max(
                            self.inference_interval,
                            1.0 / item.target_inference_fps,
                        )
                    )
                    due = self._last_started.get(camera_id, float("-inf")) + interval
                    if due <= now:
                        eligible.append(item)
                    elif next_due is None or due < next_due:
                        next_due = due
                if eligible:
                    selected = max(
                        eligible,
                        key=lambda item: (
                            item.priority + min(100.0, (now - item.submitted_at) * 0.1),
                            -item.submitted_at,
                        ),
                    )
                    self._pending.pop(selected.camera_id)
                    self._busy.add(selected.camera_id)
                    self._last_started[selected.camera_id] = now
                    return selected
                wait_seconds = 0.25
                if next_due is not None:
                    wait_seconds = max(0.001, min(wait_seconds, next_due - now))
                self._condition.wait(timeout=wait_seconds)

    def _drop_stale_pending(self, now: float) -> None:
        stale_ids = [
            camera_id
            for camera_id, item in self._pending.items()
            if camera_id not in self._busy
            and now - item.frame.captured_monotonic > self.max_frame_age_seconds
        ]
        for camera_id in stale_ids:
            item = self._pending.pop(camera_id)
            self._buffered_bytes = max(0, self._buffered_bytes - len(item.frame.buffer))
            self._dropped_stale += 1

    def _model_limit(self, model_key: str) -> threading.BoundedSemaphore:
        with self._condition:
            limit = self._model_limits.get(model_key)
            if limit is None:
                limit = threading.BoundedSemaphore(self.per_model_concurrency)
                self._model_limits[model_key] = limit
            return limit
