from __future__ import annotations

import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest
from pydantic import SecretStr

from visionguard_edge.client import EdgeMediaJobBatchResult, EdgeMediaJobItem
from visionguard_edge.identity import DeviceIdentity
from visionguard_edge.recording.media_worker import RecordingMediaWorker
from visionguard_edge.recording.playback import (
    CorruptSourceSegmentError,
    EdgePlaybackPackager,
    SourceSegment,
)
from visionguard_edge.recording.storage import RecordingPathError


def _media(path: Path, *, seconds: int = 1) -> None:
    ffmpeg = shutil.which("ffmpeg")
    if ffmpeg is None:
        pytest.skip("FFmpeg is not installed.")
    subprocess.run(
        [
            ffmpeg,
            "-hide_banner",
            "-loglevel",
            "error",
            "-f",
            "lavfi",
            "-i",
            "testsrc=size=160x120:rate=10",
            "-t",
            str(seconds),
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-f",
            "mp4",
            "-y",
            str(path),
        ],
        check=True,
        shell=False,
    )


def _packager(root: Path, work: Path) -> EdgePlaybackPackager:
    ffmpeg = shutil.which("ffmpeg")
    ffprobe = shutil.which("ffprobe")
    if ffmpeg is None or ffprobe is None:
        pytest.skip("FFmpeg/ffprobe are not installed.")
    return EdgePlaybackPackager(root=root, work_root=work, ffmpeg_path=ffmpeg, ffprobe_path=ffprobe)


def test_real_mp4_packaging_thumbnail_and_cleanup(tmp_path: Path) -> None:
    root = tmp_path / "recordings"
    media_dir = root / "camera"
    media_dir.mkdir(parents=True)
    first = media_dir / "first.mp4"
    second = media_dir / "second.mp4"
    _media(first)
    _media(second)
    packager = _packager(root, tmp_path / "work")
    first_hash = packager._checksum(first)  # noqa: SLF001 - deterministic test helper
    second_hash = packager._checksum(second)  # noqa: SLF001 - deterministic test helper

    prepared = packager.prepare_mp4(
        job_id="11111111-1111-1111-1111-111111111111",
        segments=[
            SourceSegment(
                "camera/first.mp4", first_hash, "2026-07-30T00:00:00Z", "2026-07-30T00:00:01Z"
            ),
            SourceSegment(
                "camera/second.mp4", second_hash, "2026-07-30T00:00:01Z", "2026-07-30T00:00:02Z"
            ),
        ],
    )
    thumbnail = packager.thumbnail(
        job_id="22222222-2222-2222-2222-222222222222",
        segment=SourceSegment(
            "camera/first.mp4", first_hash, "2026-07-30T00:00:00Z", "2026-07-30T00:00:01Z"
        ),
        width=160,
        height=90,
    )

    assert prepared.path.is_file()
    assert prepared.content_type == "video/mp4"
    assert prepared.size_bytes > 0
    assert len(prepared.checksum_sha256) == 64
    assert thumbnail.path.is_file()
    assert thumbnail.content_type == "image/jpeg"
    packager.cleanup_job("11111111-1111-1111-1111-111111111111")
    assert not prepared.path.exists()


def test_packaging_rejects_checksum_mismatch_and_traversal(tmp_path: Path) -> None:
    root = tmp_path / "recordings"
    media_dir = root / "camera"
    media_dir.mkdir(parents=True)
    media = media_dir / "source.mp4"
    _media(media)
    packager = _packager(root, tmp_path / "work")

    with pytest.raises(CorruptSourceSegmentError):
        packager.prepare_mp4(
            job_id="33333333-3333-3333-3333-333333333333",
            segments=[SourceSegment("camera/source.mp4", "0" * 64, "", "")],
        )
    with pytest.raises(RecordingPathError):
        packager.prepare_mp4(
            job_id="44444444-4444-4444-4444-444444444444",
            segments=[SourceSegment("../source.mp4", "0" * 64, "", "")],
        )


class _WorkerClient:
    def __init__(self, job: EdgeMediaJobItem) -> None:
        self.job = job
        self.states: list[str] = []
        self.completed: dict[str, Any] | None = None
        self.uploaded: tuple[str, str, str, dict[str, str] | None] | None = None

    def list_recording_media_jobs(
        self,
        _identity: DeviceIdentity,
        *,
        limit: int = 10,
    ) -> EdgeMediaJobBatchResult:
        return EdgeMediaJobBatchResult(jobs=[self.job][:limit])

    def update_recording_media_job_state(
        self,
        _identity: DeviceIdentity,
        *,
        job_id: str,
        status: str,
        failure_code: str | None = None,
    ) -> dict[str, Any]:
        self.states.append(status)
        return {"data": {"job_id": job_id, "status": status, "failure_code": failure_code}}

    def upload_media_file(
        self,
        *,
        upload_url: str,
        file_path: str,
        content_type: str,
        extra_headers: dict[str, str] | None = None,
    ) -> None:
        assert Path(file_path).is_file()
        self.uploaded = (upload_url, file_path, content_type, extra_headers)

    def complete_recording_media_job(
        self,
        _identity: DeviceIdentity,
        *,
        job_id: str,
        content_type: str,
        size_bytes: int,
        checksum_sha256: str,
    ) -> dict[str, Any]:
        self.completed = {
            "job_id": job_id,
            "content_type": content_type,
            "size_bytes": size_bytes,
            "checksum_sha256": checksum_sha256,
        }
        return {"data": self.completed}


def test_media_worker_processes_playback_job_and_cleans_work_dir(tmp_path: Path) -> None:
    root = tmp_path / "recordings"
    media_dir = root / "camera"
    media_dir.mkdir(parents=True)
    source = media_dir / "source.mp4"
    _media(source)
    packager = _packager(root, tmp_path / "work")
    source_hash = packager._checksum(source)  # noqa: SLF001 - deterministic test helper
    job = EdgeMediaJobItem(
        job_id="55555555-5555-5555-5555-555555555555",
        job_type="playback",
        camera_id="66666666-6666-6666-6666-666666666666",
        site_id="77777777-7777-7777-7777-777777777777",
        started_at="2026-07-30T00:00:00Z",
        ended_at="2026-07-30T00:00:01Z",
        package_format="mp4",
        source_segments=[
            {
                "edge_locator": "camera/source.mp4",
                "checksum_sha256": source_hash,
                "started_at": "2026-07-30T00:00:00Z",
                "ended_at": "2026-07-30T00:00:01Z",
            }
        ],
        upload_url="http://storage.invalid/upload",
        upload_headers={"Content-Type": "video/mp4"},
        storage_key="org/playback/55555555-5555-5555-5555-555555555555.mp4",
        content_type="video/mp4",
    )
    client = _WorkerClient(job)
    worker = RecordingMediaWorker(
        identity=DeviceIdentity(
            device_id="edge-device",
            credential=SecretStr("edge-credential"),
            heartbeat_interval_seconds=30,
        ),
        client=client,  # type: ignore[arg-type]
        packager=packager,
        poll_interval_seconds=1.0,
        max_jobs_per_poll=5,
        retry_base_seconds=1.0,
        retry_max_seconds=2.0,
        sleeper=lambda _seconds: None,
        jitter=lambda: 0.0,
    )

    snapshot = worker.poll_once()

    assert snapshot.processed == 1
    assert snapshot.failed == 0
    assert client.states == ["CLAIMED", "PREPARING", "UPLOADING"]
    assert client.uploaded is not None
    assert client.uploaded[2] == "video/mp4"
    assert client.completed is not None
    assert client.completed["content_type"] == "video/mp4"
    assert client.completed["size_bytes"] > 0
    assert len(client.completed["checksum_sha256"]) == 64
    assert not (tmp_path / "work" / job.job_id).exists()
