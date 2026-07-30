from __future__ import annotations

import io
import threading
import time
import uuid

from PIL import Image, UnidentifiedImageError

from visionguard_edge.credentials import (
    CredentialConfigurationError,
    InMemoryCameraCredentialStore,
    credential_from_url,
)
from visionguard_edge.local_analyzer_engine import (
    LocalAnalyzerEngine,
    LocalAnalyzerInferenceError,
    Point,
)
from visionguard_edge.rtsp import FFmpegStreamReader, LocalFrame, StreamReaderError

MAX_FRAME_PIXELS = 1920 * 1080


class LocalAnalyzerRuntimeError(RuntimeError):
    """Safe local runtime error surfaced through the loopback API."""


class LocalAnalyzerRuntime:
    """Bounded latest-frame runtime for browser and RTSP analyzer sources."""

    _CAMERA_ID = uuid.UUID("00000000-0000-0000-0000-000000000001")

    def __init__(
        self,
        engine: LocalAnalyzerEngine,
        *,
        ffmpeg_path: str = "ffmpeg",
        ffprobe_path: str = "ffprobe",
        sample_fps: float = 2.0,
        probe_timeout_seconds: float = 8.0,
        read_timeout_seconds: float = 15.0,
        max_frame_age_ms: float = 2000.0,
    ) -> None:
        self.engine = engine
        self.ffmpeg_path = ffmpeg_path
        self.ffprobe_path = ffprobe_path
        self.sample_fps = sample_fps
        self.probe_timeout_seconds = probe_timeout_seconds
        self.read_timeout_seconds = read_timeout_seconds
        self.max_frame_age_seconds = max_frame_age_ms / 1000.0
        self._condition = threading.Condition()
        self._stop_event = threading.Event()
        self._reader: FFmpegStreamReader | None = None
        self._capture_thread: threading.Thread | None = None
        self._inference_thread: threading.Thread | None = None
        self._pending_frame: LocalFrame | None = None
        self._source: str | None = None
        self._latest_jpeg: bytes | None = None
        self._last_error: str | None = None
        self._sequence = 0
        self._source_fps: float | None = None
        self._started_at: float | None = None
        self._frames_received = 0
        self._frames_processed = 0
        self._frames_dropped = 0

    def start_browser(self, source: str) -> dict[str, object]:
        if source not in {"upload", "webcam"}:
            raise LocalAnalyzerRuntimeError("The local browser source is invalid.")
        self.stop()
        self.engine.reset(preserve_line=True)
        with self._condition:
            self._reset_metrics()
            self._source = source
            self._last_error = None
            self._started_at = time.monotonic()
        return self.status()

    def process_jpeg(self, body: bytes) -> dict[str, object]:
        with self._condition:
            source = self._source
            self._sequence += 1
            sequence = self._sequence
            self._frames_received += 1
        if source not in {"upload", "webcam"}:
            raise LocalAnalyzerRuntimeError("Start a browser video source before sending frames.")
        try:
            with Image.open(io.BytesIO(body)) as source_image:
                if source_image.width * source_image.height > MAX_FRAME_PIXELS:
                    source_image.thumbnail((1920, 1080))
                image = source_image.convert("RGB")
                width, height = image.size
                buffer = image.tobytes()
        except (UnidentifiedImageError, OSError, ValueError) as exc:
            raise LocalAnalyzerRuntimeError("The local JPEG frame is invalid.") from exc
        payload = self.engine.process_rgb(
            buffer=buffer,
            width=width,
            height=height,
            captured_at=time.time(),
            frame_id=sequence,
        )
        with self._condition:
            self._frames_processed += 1
        return self._with_runtime_metrics(payload)

    def start_rtsp(
        self,
        *,
        url: str,
        username: str | None,
        password: str | None,
        transport: str,
    ) -> dict[str, object]:
        self.stop()
        self.engine.reset(preserve_line=True)
        try:
            credential_input = credential_from_url(
                camera_id=self._CAMERA_ID,
                url=url,
                username=username,
                password=password,
                transport=transport,
            )
            store = InMemoryCameraCredentialStore()
            store.set(credential_input)
            credential = store.get(self._CAMERA_ID)
            reader = FFmpegStreamReader(
                ffmpeg_path=self.ffmpeg_path,
                ffprobe_path=self.ffprobe_path,
                probe_timeout_seconds=self.probe_timeout_seconds,
                read_timeout_seconds=self.read_timeout_seconds,
                sample_fps=self.sample_fps,
            )
            probe = reader.probe(credential)
            reader.start(credential, probe)
        except CredentialConfigurationError as exc:
            raise LocalAnalyzerRuntimeError("The RTSP configuration is invalid.") from exc
        except StreamReaderError as exc:
            raise LocalAnalyzerRuntimeError(f"RTSP source failed: {exc.code}.") from exc
        self._stop_event.clear()
        with self._condition:
            self._reset_metrics()
            self._reader = reader
            self._source = "rtsp"
            self._source_fps = probe.observed_fps
            self._last_error = None
            self._latest_jpeg = None
            self._started_at = time.monotonic()
        self._capture_thread = threading.Thread(
            target=self._capture_loop,
            name="visionguard-local-analyzer-capture",
            daemon=True,
        )
        self._inference_thread = threading.Thread(
            target=self._inference_loop,
            name="visionguard-local-analyzer-inference",
            daemon=True,
        )
        self._capture_thread.start()
        self._inference_thread.start()
        return self.status()

    def set_line(self, start: Point, end: Point) -> dict[str, object]:
        try:
            self.engine.set_line(start, end)
        except ValueError as exc:
            raise LocalAnalyzerRuntimeError(str(exc)) from exc
        return self.status()

    def stop(self) -> dict[str, object]:
        self._stop_event.set()
        with self._condition:
            reader = self._reader
            capture = self._capture_thread
            inference = self._inference_thread
            self._reader = None
            self._capture_thread = None
            self._inference_thread = None
            self._source = None
            self._pending_frame = None
            self._condition.notify_all()
        if reader is not None:
            reader.stop()
        current = threading.current_thread()
        for thread in (capture, inference):
            if thread is not None and thread is not current:
                thread.join(timeout=5.0)
        return self.status()

    def reset(self) -> dict[str, object]:
        self.stop()
        payload = self.engine.reset()
        with self._condition:
            self._latest_jpeg = None
            self._last_error = None
            self._reset_metrics()
        return self._with_runtime_metrics(payload)

    def status(self) -> dict[str, object]:
        return self._with_runtime_metrics(self.engine.status())

    def snapshot(self) -> bytes | None:
        with self._condition:
            return self._latest_jpeg

    def _capture_loop(self) -> None:
        while not self._stop_event.is_set():
            with self._condition:
                reader = self._reader
                self._sequence += 1
                sequence = self._sequence
            if reader is None:
                return
            try:
                frame = reader.read_frame(self._CAMERA_ID, sequence)
            except StreamReaderError as exc:
                self._fail(exc.code)
                return
            with self._condition:
                self._frames_received += 1
                if self._pending_frame is not None:
                    self._frames_dropped += 1
                self._pending_frame = frame
                self._condition.notify_all()

    def _inference_loop(self) -> None:
        while not self._stop_event.is_set():
            with self._condition:
                while self._pending_frame is None and not self._stop_event.is_set():
                    self._condition.wait(timeout=0.5)
                if self._stop_event.is_set():
                    return
                frame = self._pending_frame
                self._pending_frame = None
            if frame is None:
                continue
            age = time.monotonic() - frame.captured_monotonic
            if age > self.max_frame_age_seconds:
                with self._condition:
                    self._frames_dropped += 1
                continue
            try:
                self.engine.process_rgb(
                    buffer=frame.buffer,
                    width=frame.width,
                    height=frame.height,
                    captured_at=frame.captured_utc,
                    frame_id=frame.sequence,
                )
                jpeg = _jpeg_preview(frame)
                with self._condition:
                    self._latest_jpeg = jpeg
                    self._frames_processed += 1
                    self._last_error = None
            except LocalAnalyzerInferenceError:
                self._fail("inference_failed")
                return

    def _fail(self, code: str) -> None:
        with self._condition:
            reader = self._reader
            self._reader = None
            self._source = None
            self._last_error = code
            self._stop_event.set()
            self._condition.notify_all()
        if reader is not None:
            reader.stop()

    def _with_runtime_metrics(self, payload: dict[str, object]) -> dict[str, object]:
        with self._condition:
            source = self._source
            elapsed = None if self._started_at is None else time.monotonic() - self._started_at
            capture_fps = _rate(self._frames_received, elapsed)
            inference_fps = _rate(self._frames_processed, elapsed)
            return {
                **payload,
                "running": source is not None,
                "source": source,
                "last_error": self._last_error,
                "source_fps": self._source_fps,
                "capture_fps": capture_fps,
                "inference_fps": inference_fps,
                "display_fps": inference_fps,
                "frames_received": self._frames_received,
                "frames_processed": self._frames_processed,
                "frames_dropped": self._frames_dropped,
                "capture_queue_depth": 1 if self._pending_frame is not None else 0,
                "metadata_queue_depth": 0,
            }

    def _reset_metrics(self) -> None:
        self._sequence = 0
        self._source_fps = None
        self._started_at = None
        self._frames_received = 0
        self._frames_processed = 0
        self._frames_dropped = 0
        self._pending_frame = None


def _jpeg_preview(frame: LocalFrame) -> bytes:
    image = Image.frombytes("RGB", (frame.width, frame.height), frame.buffer)
    image.thumbnail((1280, 720))
    output = io.BytesIO()
    image.save(output, format="JPEG", quality=80, optimize=True)
    return output.getvalue()


def _rate(count: int, elapsed: float | None) -> float | None:
    if elapsed is None or elapsed <= 0:
        return None
    return round(count / elapsed, 2)
