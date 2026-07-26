from __future__ import annotations

import json
import shutil
import subprocess
import time
import uuid
from collections import deque
from dataclasses import dataclass
from typing import Protocol
from urllib.parse import quote, urlunparse

from visionguard_edge.credentials import CameraCredentialSecret


class StreamReaderError(RuntimeError):
    def __init__(self, code: str, message: str = "RTSP stream operation failed.") -> None:
        super().__init__(message)
        self.code = code


@dataclass(frozen=True, slots=True)
class ProbeResult:
    width: int
    height: int
    codec: str | None
    pixel_format: str | None
    observed_fps: float | None


@dataclass(frozen=True, slots=True)
class LocalFrame:
    camera_id: uuid.UUID
    sequence: int
    captured_monotonic: float
    captured_utc: float
    width: int
    height: int
    pixel_format: str
    buffer: bytes


class StreamReader(Protocol):
    def probe(self, credential: CameraCredentialSecret) -> ProbeResult: ...

    def start(self, credential: CameraCredentialSecret, probe: ProbeResult) -> None: ...

    def read_frame(self, camera_id: uuid.UUID, sequence: int) -> LocalFrame: ...

    def stop(self) -> None: ...


class LatestFrameBuffer:
    def __init__(self) -> None:
        self._frames: deque[LocalFrame] = deque(maxlen=1)

    def push(self, frame: LocalFrame) -> None:
        self._frames.append(frame)

    def latest(self) -> LocalFrame | None:
        return self._frames[-1] if self._frames else None

    def size(self) -> int:
        return len(self._frames)


class FFmpegStreamReader:
    def __init__(
        self,
        *,
        ffmpeg_path: str = "ffmpeg",
        ffprobe_path: str = "ffprobe",
        probe_timeout_seconds: float = 8.0,
        read_timeout_seconds: float = 15.0,
        sample_fps: float = 2.0,
    ) -> None:
        self.ffmpeg_path = ffmpeg_path
        self.ffprobe_path = ffprobe_path
        self.probe_timeout_seconds = probe_timeout_seconds
        self.read_timeout_seconds = read_timeout_seconds
        self.sample_fps = sample_fps
        self.process: subprocess.Popen[bytes] | None = None
        self.frame_size = 0
        self.width = 0
        self.height = 0
        self.process_leak_count = 0

    def probe(self, credential: CameraCredentialSecret) -> ProbeResult:
        url = build_rtsp_url(credential)
        args = [
            self.ffprobe_path,
            "-v",
            "error",
            "-rtsp_transport",
            credential.transport,
            "-show_entries",
            "stream=width,height,codec_name,pix_fmt,avg_frame_rate",
            "-select_streams",
            "v:0",
            "-of",
            "json",
            url,
        ]
        try:
            result = subprocess.run(
                args,
                shell=False,
                capture_output=True,
                timeout=self.probe_timeout_seconds,
                check=False,
            )
        except subprocess.TimeoutExpired as exc:
            raise StreamReaderError("connection_timeout") from exc
        except OSError as exc:
            raise StreamReaderError("probe_unavailable") from exc
        if result.returncode != 0:
            raise StreamReaderError(categorize_ffmpeg_error(result.stderr[:4096]))
        try:
            payload = json.loads(result.stdout.decode("utf-8"))
            stream = payload["streams"][0]
            width = int(stream["width"])
            height = int(stream["height"])
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise StreamReaderError("decode_failed") from exc
        return ProbeResult(
            width=width,
            height=height,
            codec=stream.get("codec_name"),
            pixel_format=stream.get("pix_fmt"),
            observed_fps=parse_rate(stream.get("avg_frame_rate")),
        )

    def start(self, credential: CameraCredentialSecret, probe: ProbeResult) -> None:
        self.stop()
        url = build_rtsp_url(credential)
        self.width = probe.width
        self.height = probe.height
        self.frame_size = probe.width * probe.height * 3
        args = [
            self.ffmpeg_path,
            "-hide_banner",
            "-loglevel",
            "error",
            "-rtsp_transport",
            credential.transport,
            "-rw_timeout",
            str(int(self.read_timeout_seconds * 1_000_000)),
            "-i",
            url,
            "-an",
            "-vf",
            f"fps={self.sample_fps}",
            "-f",
            "rawvideo",
            "-pix_fmt",
            "rgb24",
            "pipe:1",
        ]
        try:
            self.process = subprocess.Popen(
                args,
                shell=False,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
            )
        except OSError as exc:
            raise StreamReaderError("process_unavailable") from exc

    def read_frame(self, camera_id: uuid.UUID, sequence: int) -> LocalFrame:
        if self.process is None or self.process.stdout is None:
            raise StreamReaderError("process_exited")
        start = time.monotonic()
        chunks: list[bytes] = []
        remaining = self.frame_size
        while remaining > 0:
            if time.monotonic() - start > self.read_timeout_seconds:
                self.stop()
                raise StreamReaderError("connection_timeout")
            if self.process.poll() is not None:
                self._consume_stderr()
                raise StreamReaderError("process_exited")
            chunk = self.process.stdout.read(remaining)
            if not chunk:
                self._consume_stderr()
                raise StreamReaderError("decode_failed")
            chunks.append(chunk)
            remaining -= len(chunk)
        now_monotonic = time.monotonic()
        return LocalFrame(
            camera_id=camera_id,
            sequence=sequence,
            captured_monotonic=now_monotonic,
            captured_utc=time.time(),
            width=self.width,
            height=self.height,
            pixel_format="rgb24",
            buffer=b"".join(chunks),
        )

    def stop(self) -> None:
        process = self.process
        if process is None:
            return
        leaked = False
        try:
            if process.poll() is None:
                try:
                    process.terminate()
                    process.wait(timeout=3)
                except (OSError, subprocess.TimeoutExpired):
                    try:
                        process.kill()
                        process.wait(timeout=3)
                    except (OSError, subprocess.TimeoutExpired):
                        leaked = True
        except OSError:
            leaked = True
        finally:
            self._drain(process)
            self.process = None
            if leaked:
                self.process_leak_count += 1

    @property
    def process_id(self) -> int | None:
        process = self.process
        return None if process is None or process.poll() is not None else process.pid

    def process_running(self) -> bool:
        return self.process_id is not None

    def _consume_stderr(self) -> None:
        if self.process is not None:
            self._drain(self.process)

    @staticmethod
    def _drain(process: subprocess.Popen[bytes]) -> None:
        for stream in (process.stdout, process.stderr):
            if stream is not None:
                try:
                    stream.close()
                except OSError:
                    pass


def build_rtsp_url(credential: CameraCredentialSecret) -> str:
    netloc = credential.host
    if credential.port is not None:
        netloc = f"{netloc}:{credential.port}"
    username = _secret_value(credential.username)
    password = _secret_value(credential.password)
    if username:
        userinfo = quote(username, safe="")
        if password:
            userinfo = f"{userinfo}:{quote(password, safe='')}"
        netloc = f"{userinfo}@{netloc}"
    return urlunparse((credential.scheme, netloc, credential.path, "", "", ""))


def redact_args(args: list[str]) -> list[str]:
    redacted: list[str] = []
    for value in args:
        if value.startswith("rtsp://") or value.startswith("rtsps://"):
            redacted.append("<redacted-rtsp-url>")
        else:
            redacted.append(value)
    return redacted


def ffmpeg_available(ffmpeg_path: str, ffprobe_path: str) -> dict[str, object]:
    return {
        "ffmpeg": shutil.which(ffmpeg_path) is not None,
        "ffprobe": shutil.which(ffprobe_path) is not None,
        "ffmpeg_path": ffmpeg_path,
        "ffprobe_path": ffprobe_path,
    }


def categorize_ffmpeg_error(stderr: bytes) -> str:
    text = stderr.decode("utf-8", errors="ignore").lower()
    if "401" in text or "unauthorized" in text or "authentication" in text:
        return "authentication_failed"
    if "timed out" in text or "timeout" in text:
        return "connection_timeout"
    if "not found" in text or "404" in text:
        return "stream_not_found"
    if "codec" in text:
        return "unsupported_codec"
    if "connection refused" in text or "no route" in text or "unreachable" in text:
        return "host_unreachable"
    if "invalid data" in text or "decode" in text:
        return "decode_failed"
    return "process_exited"


def parse_rate(value: object) -> float | None:
    if not isinstance(value, str) or "/" not in value:
        return None
    left, right = value.split("/", 1)
    try:
        numerator = float(left)
        denominator = float(right)
    except ValueError:
        return None
    if denominator == 0:
        return None
    return numerator / denominator


def _secret_value(value: object) -> str | None:
    if value is None:
        return None
    get_secret_value = getattr(value, "get_secret_value", None)
    if callable(get_secret_value):
        result = get_secret_value()
        return str(result) if result else None
    return str(value)
