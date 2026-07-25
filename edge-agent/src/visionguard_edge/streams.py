from __future__ import annotations

import random
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime

from visionguard_edge.client import EdgeApiClient, EdgeClientError
from visionguard_edge.config_cache import ConfigCacheStore
from visionguard_edge.credentials import (
    CameraCredentialStore,
    CredentialNotFoundError,
)
from visionguard_edge.identity import DeviceIdentity
from visionguard_edge.rtsp import (
    FFmpegStreamReader,
    LatestFrameBuffer,
    StreamReader,
    StreamReaderError,
)

StreamReaderFactory = Callable[[], StreamReader]


@dataclass(slots=True)
class BackoffState:
    base_seconds: float
    max_seconds: float
    jitter: Callable[[], float] = random.random
    attempt: int = 0

    def next_delay(self) -> float:
        delay = min(self.max_seconds, self.base_seconds * (2**self.attempt))
        jitter_window = min(delay * 0.25, max(0.0, self.max_seconds - delay))
        self.attempt += 1
        return float(delay + (jitter_window * self.jitter()))

    def reset(self) -> None:
        self.attempt = 0


@dataclass(slots=True)
class CameraStreamSession:
    camera_id: uuid.UUID
    reader: StreamReader
    backoff: BackoffState
    frame_buffer: LatestFrameBuffer = field(default_factory=LatestFrameBuffer)
    sequence: int = 0
    running: bool = False
    next_retry_at: float = 0.0
    reconnect_count: int = 0
    last_error_code: str | None = None

    def stop(self) -> None:
        self.reader.stop()
        self.running = False


class CameraStreamManager:
    def __init__(
        self,
        *,
        identity: DeviceIdentity,
        client: EdgeApiClient,
        config_cache: ConfigCacheStore,
        credential_store: CameraCredentialStore,
        reader_factory: StreamReaderFactory,
        max_streams: int,
        backoff_base_seconds: float,
        backoff_max_seconds: float,
        clock: Callable[[], float] = time.monotonic,
        jitter: Callable[[], float] = random.random,
    ) -> None:
        self.identity = identity
        self.client = client
        self.config_cache = config_cache
        self.credential_store = credential_store
        self.reader_factory = reader_factory
        self.max_streams = max_streams
        self.backoff_base_seconds = backoff_base_seconds
        self.backoff_max_seconds = backoff_max_seconds
        self.clock = clock
        self.jitter = jitter
        self.sessions: dict[uuid.UUID, CameraStreamSession] = {}

    def reconcile_once(self, *, read_frames: bool = True) -> dict[str, object]:
        cached = self.config_cache.load()
        if cached is None:
            return {"status": "no_config", "reports_sent": 0, "active_streams": 0}

        configured_ids = [
            uuid.UUID(camera.id) for camera in cached.cameras if camera.status != "disabled"
        ]
        configured_set = set(configured_ids)
        for camera_id in set(self.sessions) - configured_set:
            self.sessions.pop(camera_id).stop()

        reports: list[dict[str, object]] = []
        active_count = 0
        for camera_id in configured_ids:
            if active_count >= self.max_streams:
                reports.append(self._health(camera_id, "degraded", "stream_limit_exceeded"))
                continue
            reports.append(self._ensure_camera(camera_id, read_frames=read_frames))
            if self.sessions.get(camera_id, None) is not None:
                active_count += 1

        sent = 0
        if reports:
            try:
                result = self.client.submit_camera_health(self.identity, reports=reports)
                sent = result.accepted_count
            except EdgeClientError:
                sent = 0
        return {
            "status": "ok",
            "reports_sent": sent,
            "report_count": len(reports),
            "active_streams": len(self.sessions),
        }

    def shutdown(self) -> None:
        for session in list(self.sessions.values()):
            session.stop()
        self.sessions.clear()

    def _ensure_camera(self, camera_id: uuid.UUID, *, read_frames: bool) -> dict[str, object]:
        try:
            credential = self.credential_store.get(camera_id)
        except CredentialNotFoundError:
            self._stop_session(camera_id)
            return self._health(camera_id, "offline", "credentials_missing")

        session = self.sessions.get(camera_id)
        if session is None:
            session = CameraStreamSession(
                camera_id=camera_id,
                reader=self.reader_factory(),
                backoff=BackoffState(
                    base_seconds=self.backoff_base_seconds,
                    max_seconds=self.backoff_max_seconds,
                    jitter=self.jitter,
                ),
            )
            self.sessions[camera_id] = session

        if session.next_retry_at > self.clock():
            return self._health(
                camera_id,
                "degraded",
                session.last_error_code or "connection_timeout",
            )

        try:
            observed_fps: float | None = None
            if not session.running:
                probe = session.reader.probe(credential)
                session.reader.start(credential, probe)
                session.running = True
                session.last_error_code = None
                session.backoff.reset()
                observed_fps = probe.observed_fps
            if read_frames:
                session.sequence += 1
                frame = session.reader.read_frame(camera_id, session.sequence)
                session.frame_buffer.push(frame)
            return self._health(
                camera_id,
                "online",
                None,
                observed_fps=observed_fps,
            )
        except StreamReaderError as exc:
            session.stop()
            session.reconnect_count += 1
            session.last_error_code = exc.code
            session.next_retry_at = self.clock() + session.backoff.next_delay()
            return self._health(camera_id, "degraded", exc.code)

    def _stop_session(self, camera_id: uuid.UUID) -> None:
        session = self.sessions.pop(camera_id, None)
        if session is not None:
            session.stop()

    @staticmethod
    def _health(
        camera_id: uuid.UUID,
        status: str,
        error_code: str | None,
        *,
        observed_fps: float | None = None,
    ) -> dict[str, object]:
        payload: dict[str, object] = {
            "report_id": str(uuid.uuid4()),
            "camera_id": str(camera_id),
            "status": status,
            "edge_observed_at": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
            "safe_metadata": {"source": "edge_stream"},
        }
        if observed_fps is not None:
            payload["observed_fps"] = observed_fps
        if error_code is not None:
            payload["error_code"] = error_code
            payload["error_summary"] = error_code
        return payload


def build_default_stream_manager(
    *,
    identity: DeviceIdentity,
    client: EdgeApiClient,
    config_cache: ConfigCacheStore,
    credential_store: CameraCredentialStore,
    ffmpeg_path: str,
    ffprobe_path: str,
    probe_timeout_seconds: float,
    read_timeout_seconds: float,
    sample_fps: float,
    max_streams: int,
    backoff_base_seconds: float,
    backoff_max_seconds: float,
) -> CameraStreamManager:
    return CameraStreamManager(
        identity=identity,
        client=client,
        config_cache=config_cache,
        credential_store=credential_store,
        reader_factory=lambda: FFmpegStreamReader(
            ffmpeg_path=ffmpeg_path,
            ffprobe_path=ffprobe_path,
            probe_timeout_seconds=probe_timeout_seconds,
            read_timeout_seconds=read_timeout_seconds,
            sample_fps=sample_fps,
        ),
        max_streams=max_streams,
        backoff_base_seconds=backoff_base_seconds,
        backoff_max_seconds=backoff_max_seconds,
    )
