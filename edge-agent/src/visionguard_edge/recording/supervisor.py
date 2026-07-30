from __future__ import annotations

import os
import threading
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from visionguard_edge.config_cache import ConfigCacheStore
from visionguard_edge.credentials import CameraCredentialStore, CredentialNotFoundError
from visionguard_edge.recording.catalog import (
    RecordingCatalogue,
    RecordingCatalogueError,
    SegmentOverlapError,
)
from visionguard_edge.recording.models import (
    CameraRecordingSpec,
    GapReason,
    RecoveryState,
    SegmentState,
    ValidationState,
)
from visionguard_edge.recording.recorder import (
    FFmpegSegmentRecorder,
    RecordingError,
)
from visionguard_edge.recording.retention import RecordingRetention
from visionguard_edge.recording.storage import available_storage_bytes, safe_path
from visionguard_edge.recording.sync import RecordingMetadataSync


@dataclass(slots=True)
class _RecordingWorker:
    spec: CameraRecordingSpec
    stop_event: threading.Event
    thread: threading.Thread
    gap_id: str | None = None
    gap_started_at: datetime | None = None
    restart_count: int = 0
    last_finalization_latency_ms: int | None = None
    last_finalized_at: datetime | None = None
    last_failure_code: str | None = None


class RecordingSupervisor:
    """Supervises isolated rolling-recording workers using cached safe configuration."""

    def __init__(
        self,
        *,
        config_cache: ConfigCacheStore,
        credential_store: CameraCredentialStore,
        catalogue: RecordingCatalogue,
        recorder: FFmpegSegmentRecorder,
        retention: RecordingRetention,
        sync: RecordingMetadataSync,
        max_cameras: int,
        retry_base_seconds: float,
        retry_max_seconds: float,
        shutdown_timeout_seconds: float,
    ) -> None:
        self.config_cache = config_cache
        self.credential_store = credential_store
        self.catalogue = catalogue
        self.recorder = recorder
        self.retention = retention
        self.sync = sync
        self.max_cameras = max_cameras
        self.retry_base_seconds = retry_base_seconds
        self.retry_max_seconds = retry_max_seconds
        self.shutdown_timeout_seconds = shutdown_timeout_seconds
        self._workers: dict[uuid.UUID, _RecordingWorker] = {}
        self._lock = threading.RLock()
        self._stopping = threading.Event()
        self._reconciled = False
        self._restart_counts: dict[uuid.UUID, int] = {}

    def reconcile(self) -> None:
        specs = self._configured_specs()
        if not self._reconciled:
            self._startup_reconcile(specs)
            self._reconciled = True
        selected = {item.camera_id: item for item in specs[: self.max_cameras]}
        with self._lock:
            current = set(self._workers)
        for camera_id in current - set(selected):
            self._stop_worker(camera_id, GapReason.CONFIGURATION_CHANGE)
        for camera_id, spec in selected.items():
            with self._lock:
                worker = self._workers.get(camera_id)
            if worker is None:
                self._start_worker(spec)
            elif worker.spec != spec or not worker.thread.is_alive():
                self._stop_worker(camera_id, GapReason.CONFIGURATION_CHANGE)
                self._start_worker(spec)
        self.retention.apply()
        self.sync.flush()

    def shutdown(self) -> None:
        self._stopping.set()
        with self._lock:
            camera_ids = list(self._workers)
        for camera_id in camera_ids:
            self._stop_worker(camera_id, GapReason.MANUAL_STOP)
        self.sync.flush()

    def telemetry(self) -> dict[str, object]:
        free, total = available_storage_bytes(self.recorder.root)
        catalogue = self.catalogue.stats()
        with self._lock:
            cameras = {
                str(camera_id): {
                    "state": "recording" if worker.thread.is_alive() else "stopped",
                    "last_finalized_segment_at": (
                        None
                        if worker.last_finalized_at is None
                        else worker.last_finalized_at.isoformat()
                    ),
                    "recorder_restart_count": worker.restart_count,
                    "safe_failure_code": worker.last_failure_code,
                    "gap_open": worker.gap_id is not None,
                    "current_gap_duration_seconds": (
                        None
                        if worker.gap_started_at is None
                        else max(
                            0.0,
                            (datetime.now(UTC) - worker.gap_started_at).total_seconds(),
                        )
                    ),
                    "segment_finalization_latency_ms": (worker.last_finalization_latency_ms),
                }
                for camera_id, worker in self._workers.items()
            }
        return {
            "cameras": cameras,
            "bytes_recorded": catalogue["bytes_recorded"],
            "available_storage_bytes": free,
            "configured_storage_bytes": total,
            "storage_reserve_met": free >= self.retention.reserve_bytes,
            "corrupt_or_quarantined_segments": catalogue["corrupt_or_quarantined"],
            "catalogue_writing": catalogue["writing"],
            "local_catalogue_backlog": (catalogue["writing"] + catalogue["sync_backlog"]),
            "cloud_sync_backlog": catalogue["sync_backlog"],
        }

    def _configured_specs(self) -> list[CameraRecordingSpec]:
        cached = self.config_cache.load()
        if cached is None or cached.organization_id is None or cached.edge_device_id is None:
            return []
        specs: list[CameraRecordingSpec] = []
        for camera in cached.cameras:
            policy = camera.recording
            if policy is None or not policy.enabled or camera.site_id is None:
                continue
            specs.append(
                CameraRecordingSpec(
                    organization_id=uuid.UUID(cached.organization_id),
                    site_id=uuid.UUID(camera.site_id),
                    edge_device_id=uuid.UUID(cached.edge_device_id),
                    camera_id=uuid.UUID(camera.id),
                    segment_duration_seconds=policy.segment_duration_seconds,
                    retention_days=policy.retention_days,
                    record_audio=policy.record_audio,
                )
            )
        return specs

    def _start_worker(self, spec: CameraRecordingSpec) -> None:
        stop_event = threading.Event()
        restart_count = self._restart_counts.get(spec.camera_id, -1) + 1
        self._restart_counts[spec.camera_id] = restart_count
        worker = _RecordingWorker(
            spec=spec,
            stop_event=stop_event,
            thread=threading.Thread(),
            restart_count=restart_count,
        )
        thread = threading.Thread(
            target=self._worker_loop,
            args=(worker,),
            name=f"visionguard-recorder-{str(spec.camera_id)[:8]}",
            daemon=False,
        )
        worker.thread = thread
        with self._lock:
            self._workers[spec.camera_id] = worker
        thread.start()

    def _stop_worker(self, camera_id: uuid.UUID, reason: GapReason) -> None:
        with self._lock:
            worker = self._workers.pop(camera_id, None)
        if worker is None:
            return
        worker.stop_event.set()
        worker.thread.join(timeout=self.shutdown_timeout_seconds)
        if worker.gap_id is None:
            worker.gap_id = str(uuid.uuid4())
            self.catalogue.open_gap(
                gap_id=worker.gap_id,
                spec=worker.spec,
                started_at=datetime.now(UTC),
                reason=reason,
                detection_source="recorder_supervisor",
            )
        self.catalogue.close_open_gaps(
            camera_id=str(camera_id),
            ended_at=datetime.now(UTC),
            recovery_state=RecoveryState.UNRECOVERABLE,
        )

    def _worker_loop(self, worker: _RecordingWorker) -> None:
        attempt = 0
        while not self._stopping.is_set() and not worker.stop_event.is_set():
            if not self.retention.reserve_available():
                self._open_gap(worker, GapReason.STORAGE_RESERVE, "retention_guard")
                worker.last_failure_code = "storage_reserve"
                worker.stop_event.wait(self.retry_max_seconds)
                continue
            try:
                credential = self.credential_store.get(worker.spec.camera_id)
                segment_id = self.recorder.record_one(
                    spec=worker.spec,
                    credential=credential,
                    stop_event=worker.stop_event,
                )
                worker.last_finalized_at = datetime.now(UTC)
                record = self.catalogue.get(segment_id)
                if record is not None and record.finalized_at is not None:
                    worker.last_finalization_latency_ms = max(
                        0,
                        round((record.finalized_at - record.ended_at).total_seconds() * 1000),
                    )
                worker.last_failure_code = None
                if worker.gap_id is not None:
                    self.catalogue.close_open_gaps(
                        camera_id=str(worker.spec.camera_id),
                        ended_at=worker.last_finalized_at,
                        recovery_state=RecoveryState.RECOVERED,
                        related_segment_id=segment_id,
                    )
                    worker.gap_id = None
                    worker.gap_started_at = None
                attempt = 0
            except CredentialNotFoundError:
                worker.last_failure_code = "credential_unavailable"
                self._open_gap(worker, GapReason.STREAM_UNAVAILABLE, "credential_store")
            except RecordingError as exc:
                worker.last_failure_code = exc.code
                reason = (
                    GapReason.OUT_OF_SPACE
                    if str(exc) == "out_of_space"
                    else GapReason.CAMERA_DISCONNECTED
                )
                self._open_gap(worker, reason, "ffmpeg_recorder")
            except SegmentOverlapError:
                worker.last_failure_code = "clock_discontinuity"
                self._open_gap(
                    worker,
                    GapReason.CLOCK_DISCONTINUITY,
                    "catalogue_overlap_guard",
                )
            except RecordingCatalogueError:
                worker.last_failure_code = "catalogue_failure"
                self._open_gap(worker, GapReason.RECORDER_CRASH, "recording_catalogue")
            if worker.stop_event.is_set() or self._stopping.is_set():
                break
            delay = min(self.retry_max_seconds, self.retry_base_seconds * (2**attempt))
            attempt = min(attempt + 1, 16)
            worker.stop_event.wait(delay)

    def _open_gap(
        self,
        worker: _RecordingWorker,
        reason: GapReason,
        detection_source: str,
    ) -> None:
        if worker.gap_id is not None:
            return
        worker.gap_id = str(uuid.uuid4())
        worker.gap_started_at = datetime.now(UTC)
        self.catalogue.open_gap(
            gap_id=worker.gap_id,
            spec=worker.spec,
            started_at=datetime.now(UTC),
            reason=reason,
            detection_source=detection_source,
        )

    def _startup_reconcile(self, specs: list[CameraRecordingSpec]) -> None:
        by_camera = {str(item.camera_id): item for item in specs}
        for segment in self.catalogue.writing_segments():
            spec = by_camera.get(segment.camera_id)
            if spec is None:
                self.catalogue.mark_segment(
                    segment.segment_id,
                    state=SegmentState.FAILED,
                    validation=ValidationState.FAILED,
                    reason="camera_not_recording_enabled",
                )
                continue
            final_path = safe_path(self.recorder.root, segment.relative_locator)
            part_path = final_path.with_suffix(f"{final_path.suffix}.part")
            recoverable = final_path if final_path.is_file() else part_path
            if not recoverable.is_file():
                self._mark_unrecoverable_restart(segment.segment_id, spec)
                continue
            try:
                probe = self.recorder.probe(recoverable)
                if recoverable == part_path:
                    os.replace(part_path, final_path)
                self.catalogue.finalize_segment(
                    segment_id=segment.segment_id,
                    ended_at=segment.started_at + timedelta(seconds=probe.duration_seconds),
                    probe=probe,
                    byte_size=final_path.stat().st_size,
                    checksum_sha256=self.recorder.checksum(final_path),
                )
            except (OSError, RecordingError):
                self.catalogue.mark_segment(
                    segment.segment_id,
                    state=SegmentState.QUARANTINED,
                    validation=ValidationState.FAILED,
                    reason="startup_validation_failed",
                )
                self.catalogue.open_gap(
                    gap_id=str(uuid.uuid4()),
                    spec=spec,
                    started_at=segment.started_at,
                    reason=GapReason.CORRUPT_SEGMENT,
                    detection_source="startup_reconciliation",
                    related_segment_id=segment.segment_id,
                )
        for spec in specs:
            self._reconcile_missing_files(spec)

    def _reconcile_missing_files(self, spec: CameraRecordingSpec) -> None:
        for segment in self.catalogue.list_camera(str(spec.camera_id)):
            if segment.state not in {SegmentState.AVAILABLE, SegmentState.FINALIZED}:
                continue
            try:
                path = safe_path(self.recorder.root, segment.relative_locator)
            except ValueError:
                path = None
            if path is not None and path.is_file():
                try:
                    self.recorder.probe(path)
                    checksum_valid = (
                        segment.checksum_sha256 is None
                        or self.recorder.checksum(path) == segment.checksum_sha256
                    )
                except RecordingError:
                    checksum_valid = False
                if checksum_valid:
                    continue
                locator = self.recorder.quarantine(path, spec.camera_id, segment.segment_id)
                if locator is not None:
                    self.catalogue.relocate(segment.segment_id, locator)
                self.catalogue.mark_segment(
                    segment.segment_id,
                    state=SegmentState.QUARANTINED,
                    validation=ValidationState.FAILED,
                    reason="catalogued_file_corrupt",
                )
                self.catalogue.open_gap(
                    gap_id=str(uuid.uuid4()),
                    spec=spec,
                    started_at=segment.started_at,
                    reason=GapReason.CORRUPT_SEGMENT,
                    detection_source="checksum_reconciliation",
                    related_segment_id=segment.segment_id,
                )
                continue
            self.catalogue.mark_segment(
                segment.segment_id,
                state=SegmentState.FAILED,
                validation=ValidationState.FAILED,
                reason="catalogued_file_missing",
            )
            self.catalogue.open_gap(
                gap_id=str(uuid.uuid4()),
                spec=spec,
                started_at=segment.started_at,
                reason=GapReason.UNKNOWN,
                detection_source="missing_file_reconciliation",
                related_segment_id=segment.segment_id,
            )

    def _reconcile_orphan_files(self, spec: CameraRecordingSpec) -> None:
        camera_root = safe_path(self.recorder.root, str(spec.camera_id))
        if not camera_root.is_dir():
            return
        known = self.catalogue.known_locators(str(spec.camera_id))
        for path in camera_root.rglob("*.mp4"):
            relative = path.relative_to(self.recorder.root).as_posix()
            if relative in known or path.is_symlink():
                continue
            try:
                segment_id = str(uuid.UUID(path.stem))
                probe = self.recorder.probe(path)
                ended_at = datetime.fromtimestamp(path.stat().st_mtime, tz=UTC)
                started_at = ended_at - timedelta(seconds=probe.duration_seconds)
                self.catalogue.begin_segment(
                    segment_id=segment_id,
                    spec=spec,
                    started_at=started_at,
                    planned_end_at=ended_at,
                    relative_locator=relative,
                    retention_expires_at=ended_at + timedelta(days=spec.retention_days),
                )
                self.catalogue.finalize_segment(
                    segment_id=segment_id,
                    ended_at=ended_at,
                    probe=probe,
                    byte_size=path.stat().st_size,
                    checksum_sha256=self.recorder.checksum(path),
                )
            except (OSError, ValueError, RecordingError, SegmentOverlapError):
                # Ownership is proven by the configured camera directory, but
                # ambiguous or invalid media must not become AVAILABLE.
                self.recorder.quarantine(path, spec.camera_id, path.stem)
                self.catalogue.open_gap(
                    gap_id=str(uuid.uuid4()),
                    spec=spec,
                    started_at=datetime.now(UTC),
                    reason=GapReason.CORRUPT_SEGMENT,
                    detection_source="orphan_reconciliation",
                )

    def _mark_unrecoverable_restart(
        self,
        segment_id: str,
        spec: CameraRecordingSpec,
    ) -> None:
        record = self.catalogue.get(segment_id)
        if record is None:
            return
        self.catalogue.mark_segment(
            segment_id,
            state=SegmentState.FAILED,
            validation=ValidationState.FAILED,
            reason="edge_restart_incomplete_segment",
        )
        self.catalogue.open_gap(
            gap_id=str(uuid.uuid4()),
            spec=spec,
            started_at=record.started_at,
            reason=GapReason.EDGE_RESTART,
            detection_source="startup_reconciliation",
            related_segment_id=segment_id,
        )
