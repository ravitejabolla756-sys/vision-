from __future__ import annotations

import logging
import random
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass

from visionguard_edge.client import EdgeApiClient, EdgeClientError, EdgeMediaJobItem
from visionguard_edge.identity import DeviceIdentity
from visionguard_edge.recording.playback import (
    EdgePlaybackPackager,
    MissingSourceSegmentError,
    PlaybackPackagingError,
    PreparedMedia,
    SourceSegment,
)

LOGGER = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class RecordingMediaWorkerSnapshot:
    processed: int
    failed: int
    last_error: str | None


class RecordingMediaWorker:
    def __init__(
        self,
        *,
        identity: DeviceIdentity,
        client: EdgeApiClient,
        packager: EdgePlaybackPackager,
        poll_interval_seconds: float,
        max_jobs_per_poll: int,
        retry_base_seconds: float,
        retry_max_seconds: float,
        sleeper: Callable[[float], None] = time.sleep,
        jitter: Callable[[], float] = random.random,
    ) -> None:
        self.identity = identity
        self.client = client
        self.packager = packager
        self.poll_interval_seconds = poll_interval_seconds
        self.max_jobs_per_poll = max_jobs_per_poll
        self.retry_base_seconds = retry_base_seconds
        self.retry_max_seconds = retry_max_seconds
        self.sleeper = sleeper
        self.jitter = jitter
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._processed = 0
        self._failed = 0
        self._last_error: str | None = None

    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(
            target=self.run,
            name="visionguard-recording-media-worker",
            daemon=True,
        )
        self._thread.start()

    def stop(self, *, timeout_seconds: float = 15.0) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=timeout_seconds)

    def snapshot(self) -> RecordingMediaWorkerSnapshot:
        return RecordingMediaWorkerSnapshot(
            processed=self._processed,
            failed=self._failed,
            last_error=self._last_error,
        )

    def run(self) -> None:
        attempt = 0
        while not self._stop.is_set():
            try:
                self.poll_once()
                attempt = 0
                self._sleep(self.poll_interval_seconds)
            except EdgeClientError as exc:
                attempt += 1
                self._last_error = exc.__class__.__name__
                delay = min(self.retry_max_seconds, self.retry_base_seconds * (2 ** (attempt - 1)))
                delay += min(delay * 0.25, max(0.0, self.retry_max_seconds - delay)) * self.jitter()
                LOGGER.warning(
                    "Recording media worker backend call failed",
                    extra={"error": self._last_error},
                )
                self._sleep(delay)

    def poll_once(self) -> RecordingMediaWorkerSnapshot:
        batch = self.client.list_recording_media_jobs(
            self.identity,
            limit=self.max_jobs_per_poll,
        )
        for job in batch.jobs:
            if self._stop.is_set():
                break
            self._process_job(job)
        return self.snapshot()

    def _process_job(self, job: EdgeMediaJobItem) -> None:
        job_id = job.job_id
        try:
            self.client.update_recording_media_job_state(
                self.identity,
                job_id=job_id,
                status="CLAIMED",
            )
            self.client.update_recording_media_job_state(
                self.identity,
                job_id=job_id,
                status="PREPARING",
            )
            prepared = self._prepare(job)
            self.client.update_recording_media_job_state(
                self.identity,
                job_id=job_id,
                status="UPLOADING",
            )
            self.client.upload_media_file(
                upload_url=job.upload_url,
                file_path=str(prepared.path),
                content_type=prepared.content_type,
                extra_headers=job.upload_headers,
            )
            self.client.complete_recording_media_job(
                self.identity,
                job_id=job_id,
                content_type=prepared.content_type,
                size_bytes=prepared.size_bytes,
                checksum_sha256=prepared.checksum_sha256,
            )
            self._processed += 1
        except PlaybackPackagingError as exc:
            self._failed += 1
            self._last_error = exc.code
            self.client.update_recording_media_job_state(
                self.identity,
                job_id=job_id,
                status="FAILED",
                failure_code=exc.code,
            )
        except EdgeClientError:
            raise
        finally:
            self.packager.cleanup_job(job_id)

    def _prepare(self, job: EdgeMediaJobItem) -> PreparedMedia:
        sources = [
            SourceSegment(
                edge_locator=str(item["edge_locator"]),
                checksum_sha256=str(item["checksum_sha256"]),
                started_at=str(item["started_at"]),
                ended_at=str(item["ended_at"]),
            )
            for item in job.source_segments
        ]
        if job.job_type == "playback":
            return self.packager.prepare_mp4(job_id=job.job_id, segments=sources)
        if job.job_type == "clip_export":
            return self.packager.prepare_mp4(job_id=job.job_id, segments=sources)
        if job.job_type == "thumbnail":
            if not sources:
                raise MissingSourceSegmentError("thumbnail source segment is unavailable")
            return self.packager.thumbnail(
                job_id=job.job_id,
                segment=sources[0],
                width=job.width or 320,
                height=job.height or 180,
            )
        raise PlaybackPackagingError("unsupported_media_job_type")

    def _sleep(self, seconds: float) -> None:
        deadline = time.monotonic() + max(0.0, seconds)
        while not self._stop.is_set() and time.monotonic() < deadline:
            self.sleeper(min(0.25, max(0.0, deadline - time.monotonic())))

