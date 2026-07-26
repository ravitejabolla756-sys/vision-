from __future__ import annotations

import subprocess
import time
import uuid
from types import SimpleNamespace
from typing import Any

import pytest
from pydantic import SecretStr

from visionguard_edge.credentials import CameraCredentialSecret
from visionguard_edge.rtsp import (
    FFmpegStreamReader,
    LatestFrameBuffer,
    LocalFrame,
    StreamReaderError,
    build_rtsp_url,
    categorize_ffmpeg_error,
    redact_args,
)


def _credential() -> CameraCredentialSecret:
    return CameraCredentialSecret(
        camera_id=uuid.uuid4(),
        scheme="rtsp",
        host="camera.local",
        port=554,
        path="/stream",
        username=SecretStr("operator"),
        password=SecretStr("private-password"),
        transport="tcp",
        version=1,
        updated_at=time.time(),
    )


def test_build_url_and_redaction_keep_secrets_out_of_logs() -> None:
    url = build_rtsp_url(_credential())

    assert url.startswith("rtsp://operator:private-password@camera.local:554/stream")
    assert redact_args(["ffprobe", url]) == ["ffprobe", "<redacted-rtsp-url>"]


def test_probe_uses_argument_list_and_shell_false(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: dict[str, Any] = {}

    def fake_run(args: list[str], **kwargs: object) -> subprocess.CompletedProcess[bytes]:
        seen["args"] = args
        seen["shell"] = kwargs["shell"]
        return subprocess.CompletedProcess(
            args=args,
            returncode=0,
            stdout=(
                b'{"streams":[{"width":640,"height":360,"codec_name":"h264",'
                b'"pix_fmt":"yuv420p","avg_frame_rate":"30/1"}]}'
            ),
            stderr=b"",
        )

    monkeypatch.setattr(subprocess, "run", fake_run)

    probe = FFmpegStreamReader().probe(_credential())

    assert seen["shell"] is False
    assert isinstance(seen["args"], list)
    assert probe.width == 640
    assert probe.observed_fps == 30


def test_probe_timeout_reports_safe_category(monkeypatch: pytest.MonkeyPatch) -> None:
    def fake_run(*_args: object, **_kwargs: object) -> subprocess.CompletedProcess[bytes]:
        raise subprocess.TimeoutExpired(cmd=["ffprobe"], timeout=1)

    monkeypatch.setattr(subprocess, "run", fake_run)

    with pytest.raises(StreamReaderError, match="RTSP"):
        FFmpegStreamReader().probe(_credential())


def test_latest_frame_buffer_drops_stale_frames() -> None:
    buffer = LatestFrameBuffer()
    camera_id = uuid.uuid4()
    first = LocalFrame(camera_id, 1, 1.0, 1.0, 1, 1, "rgb24", b"111")
    second = LocalFrame(camera_id, 2, 2.0, 2.0, 1, 1, "rgb24", b"222")

    buffer.push(first)
    buffer.push(second)

    assert buffer.size() == 1
    assert buffer.latest() == second


def test_error_categorization_is_bounded() -> None:
    assert categorize_ffmpeg_error(b"401 Unauthorized") == "authentication_failed"
    assert categorize_ffmpeg_error(b"Connection timed out") == "connection_timeout"
    assert categorize_ffmpeg_error(b"Connection refused") == "host_unreachable"


def test_ffmpeg_reader_sets_io_timeout_and_cleans_up_process(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seen: dict[str, Any] = {}

    class FakeProcess:
        pid = 1234

        def __init__(self) -> None:
            from io import BytesIO

            self.returncode: int | None = None
            self.stdout = BytesIO()
            self.stderr = BytesIO()

        def poll(self) -> int | None:
            return self.returncode

        def terminate(self) -> None:
            self.returncode = 0

        def wait(self, timeout: float) -> int:
            return 0

        def kill(self) -> None:
            self.returncode = -9

    def fake_popen(args: list[str], **kwargs: object) -> FakeProcess:
        seen["args"] = args
        seen["stderr"] = kwargs["stderr"]
        return FakeProcess()

    monkeypatch.setattr(subprocess, "Popen", fake_popen)
    reader = FFmpegStreamReader(read_timeout_seconds=7)
    reader.start(
        _credential(),
        probe=SimpleNamespace(width=2, height=2),  # type: ignore[arg-type]
    )

    assert "-rw_timeout" in seen["args"]
    assert "7000000" in seen["args"]
    assert seen["stderr"] == subprocess.DEVNULL
    assert reader.process_running()
    reader.stop()
    assert not reader.process_running()


def test_ffmpeg_reader_records_unrecoverable_process_leak(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class LeakedProcess:
        pid = 999

        def __init__(self) -> None:
            from io import BytesIO

            self.stdout = BytesIO()
            self.stderr = BytesIO()

        def poll(self) -> None:
            return None

        def terminate(self) -> None:
            return None

        def wait(self, timeout: float) -> int:
            raise subprocess.TimeoutExpired(cmd=["ffmpeg"], timeout=timeout)

        def kill(self) -> None:
            return None

    monkeypatch.setattr(subprocess, "Popen", lambda *_args, **_kwargs: LeakedProcess())
    reader = FFmpegStreamReader()
    reader.start(
        _credential(),
        probe=SimpleNamespace(width=2, height=2),  # type: ignore[arg-type]
    )

    reader.stop()

    assert reader.process_leak_count == 1
    assert not reader.process_running()
