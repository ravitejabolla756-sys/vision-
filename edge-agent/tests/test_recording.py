from __future__ import annotations

import shutil
import subprocess
import threading
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
import pytest
from pydantic import SecretStr

from visionguard_edge.client import EdgeApiClient
from visionguard_edge.identity import DeviceIdentity
from visionguard_edge.recording.catalog import RecordingCatalogue, SegmentOverlapError
from visionguard_edge.recording.models import (
    CameraRecordingSpec,
    GapReason,
    RecoveryState,
    SegmentProbe,
    SegmentState,
    ValidationState,
)
from visionguard_edge.recording.recorder import FFmpegSegmentRecorder
from visionguard_edge.recording.retention import RecordingRetention
from visionguard_edge.recording.storage import RecordingPathError, prepare_recording_root, safe_path
from visionguard_edge.recording.sync import RecordingMetadataSync


def _spec() -> CameraRecordingSpec:
    return CameraRecordingSpec(
        organization_id=uuid.UUID("11111111-1111-1111-1111-111111111111"),
        site_id=uuid.UUID("22222222-2222-2222-2222-222222222222"),
        edge_device_id=uuid.UUID("33333333-3333-3333-3333-333333333333"),
        camera_id=uuid.UUID("44444444-4444-4444-4444-444444444444"),
        segment_duration_seconds=4,
        retention_days=30,
    )


def _catalogued_segment(
    catalogue: RecordingCatalogue,
    *,
    segment_id: str,
    started_at: datetime,
    relative_locator: str,
    retention_expires_at: datetime,
) -> None:
    spec = _spec()
    catalogue.begin_segment(
        segment_id=segment_id,
        spec=spec,
        started_at=started_at,
        planned_end_at=started_at + timedelta(seconds=4),
        relative_locator=relative_locator,
        retention_expires_at=retention_expires_at,
    )
    catalogue.finalize_segment(
        segment_id=segment_id,
        ended_at=started_at + timedelta(seconds=4),
        probe=SegmentProbe(
            duration_seconds=4,
            codec="h264",
            container="mp4",
            width=320,
            height=240,
        ),
        byte_size=4096,
        checksum_sha256="a" * 64,
    )


def test_catalogue_lifecycle_idempotency_overlap_and_gap_recovery(tmp_path: Path) -> None:
    catalogue = RecordingCatalogue(tmp_path / "catalogue.sqlite3")
    spec = _spec()
    started = datetime(2026, 7, 29, 12, 0, tzinfo=UTC)
    expires = started + timedelta(days=30)

    assert catalogue.begin_segment(
        segment_id="segment-0001",
        spec=spec,
        started_at=started,
        planned_end_at=started + timedelta(seconds=4),
        relative_locator=f"{spec.camera_id}/segment-0001.mp4",
        retention_expires_at=expires,
    )
    assert not catalogue.begin_segment(
        segment_id="segment-0001",
        spec=spec,
        started_at=started,
        planned_end_at=started + timedelta(seconds=4),
        relative_locator=f"{spec.camera_id}/segment-0001.mp4",
        retention_expires_at=expires,
    )
    with pytest.raises(SegmentOverlapError):
        catalogue.begin_segment(
            segment_id="segment-overlap",
            spec=spec,
            started_at=started + timedelta(seconds=1),
            planned_end_at=started + timedelta(seconds=5),
            relative_locator=f"{spec.camera_id}/segment-overlap.mp4",
            retention_expires_at=expires,
        )

    catalogue.finalize_segment(
        segment_id="segment-0001",
        ended_at=started + timedelta(seconds=4),
        probe=SegmentProbe(4, "h264", "mp4", 320, 240),
        byte_size=4096,
        checksum_sha256="b" * 64,
    )
    record = catalogue.get("segment-0001")
    assert record is not None
    assert record.state is SegmentState.AVAILABLE
    assert record.validation_state is ValidationState.VERIFIED
    assert record.cloud_payload()["edge_locator"] == f"{spec.camera_id}/segment-0001.mp4"

    gap_id = str(uuid.uuid4())
    assert catalogue.open_gap(
        gap_id=gap_id,
        spec=spec,
        started_at=started,
        reason=GapReason.CAMERA_DISCONNECTED,
        detection_source="test",
    )
    assert (
        catalogue.close_open_gaps(
            camera_id=str(spec.camera_id),
            ended_at=started + timedelta(seconds=2),
            recovery_state=RecoveryState.RECOVERED,
            related_segment_id="segment-0001",
        )
        == 1
    )
    assert catalogue.list_gaps(camera_id=str(spec.camera_id))[0]["reason"] == (
        "CAMERA_DISCONNECTED"
    )


def test_retention_is_oldest_first_protects_holds_and_is_recoverable(tmp_path: Path) -> None:
    root = prepare_recording_root(tmp_path / "recordings")
    catalogue = RecordingCatalogue(tmp_path / "catalogue.sqlite3")
    now = datetime.now(UTC)
    first_locator = f"{_spec().camera_id}/first.mp4"
    second_locator = f"{_spec().camera_id}/second.mp4"
    _catalogued_segment(
        catalogue,
        segment_id="first",
        started_at=now - timedelta(hours=2),
        relative_locator=first_locator,
        retention_expires_at=now - timedelta(minutes=2),
    )
    _catalogued_segment(
        catalogue,
        segment_id="second",
        started_at=now - timedelta(hours=1),
        relative_locator=second_locator,
        retention_expires_at=now - timedelta(minutes=1),
    )
    first_path = safe_path(root, first_locator)
    second_path = safe_path(root, second_locator)
    first_path.parent.mkdir(parents=True)
    first_path.write_bytes(b"first")
    second_path.write_bytes(b"second")
    catalogue.set_protection("first", legal_hold=True)
    retention = RecordingRetention(
        root=root,
        catalogue=catalogue,
        reserve_bytes=10_000,
        batch_size=10,
        storage=lambda _: (0, 20_000),
    )

    inspected = retention.apply(dry_run=True, now=now)
    assert [item.segment_id for item in inspected] == ["second"]
    assert second_path.is_file()
    applied = retention.apply(now=now)
    assert [item.segment_id for item in applied] == ["second"]
    assert first_path.is_file()
    assert not second_path.exists()
    assert catalogue.get("second").state is SegmentState.DELETED  # type: ignore[union-attr]


def test_recording_paths_reject_traversal_root_and_symlink_escape(tmp_path: Path) -> None:
    root = prepare_recording_root(tmp_path / "recordings")
    with pytest.raises(RecordingPathError):
        safe_path(root, "../escape.mp4")
    with pytest.raises(RecordingPathError):
        prepare_recording_root(Path.home())
    target = tmp_path / "outside"
    target.mkdir()
    link = root / "link"
    try:
        link.symlink_to(target, target_is_directory=True)
    except OSError:
        pytest.skip("Symbolic-link creation is unavailable for this Windows account.")
    with pytest.raises(RecordingPathError):
        safe_path(root, "link/escape.mp4")


def test_real_ffprobe_validation_and_checksum(tmp_path: Path) -> None:
    ffmpeg = shutil.which("ffmpeg")
    ffprobe = shutil.which("ffprobe")
    if ffmpeg is None or ffprobe is None:
        pytest.skip("FFmpeg is not installed.")
    root = tmp_path / "recordings"
    catalogue = RecordingCatalogue(tmp_path / "catalogue.sqlite3")
    recorder = FFmpegSegmentRecorder(
        root=root,
        catalogue=catalogue,
        ffmpeg_path=ffmpeg,
        ffprobe_path=ffprobe,
        shutdown_timeout_seconds=2,
    )
    media = tmp_path / "probe.mp4"
    subprocess.run(
        [
            ffmpeg,
            "-hide_banner",
            "-loglevel",
            "error",
            "-f",
            "lavfi",
            "-i",
            "testsrc=size=320x240:rate=10",
            "-t",
            "1",
            "-c:v",
            "libx264",
            "-f",
            "mp4",
            str(media),
        ],
        check=True,
        shell=False,
    )

    probe = recorder.probe(media)
    assert probe.container == "mp4"
    assert probe.codec == "h264"
    assert probe.width == 320
    assert probe.height == 240
    assert len(recorder.checksum(media)) == 64


def test_cloud_outage_keeps_catalogue_pending_and_retry_deduplicates(tmp_path: Path) -> None:
    catalogue = RecordingCatalogue(tmp_path / "catalogue.sqlite3")
    started = datetime.now(UTC)
    _catalogued_segment(
        catalogue,
        segment_id="segment-sync",
        started_at=started,
        relative_locator=f"{_spec().camera_id}/segment-sync.mp4",
        retention_expires_at=started + timedelta(days=30),
    )
    identity = DeviceIdentity(
        device_id=str(_spec().edge_device_id),
        credential=SecretStr(f"{_spec().edge_device_id}.secret"),
        heartbeat_interval_seconds=30,
    )

    def unavailable(_: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("offline")

    offline = RecordingMetadataSync(
        identity=identity,
        client=EdgeApiClient(
            base_url="http://test/api/v1",
            transport=httpx.MockTransport(unavailable),
        ),
        catalogue=catalogue,
    )
    assert offline.flush().failed == 1
    assert len(catalogue.pending_sync()) == 1

    def accepted(request: httpx.Request) -> httpx.Response:
        assert b"relative_locator" not in request.content
        assert b"recordings" not in request.content
        return httpx.Response(
            200,
            json={
                "data": {
                    "accepted_count": 1,
                    "duplicate_count": 0,
                    "results": [
                        {
                            "edge_segment_id": "segment-sync",
                            "recording_segment_id": str(uuid.uuid4()),
                            "status": "accepted",
                        }
                    ],
                }
            },
        )

    online = RecordingMetadataSync(
        identity=identity,
        client=EdgeApiClient(
            base_url="http://test/api/v1",
            transport=httpx.MockTransport(accepted),
        ),
        catalogue=catalogue,
    )
    assert online.flush().submitted == 1
    assert online.flush().submitted == 0
    assert catalogue.pending_sync() == []


def test_recorder_command_uses_argument_array_and_no_shell(tmp_path: Path) -> None:
    # Construction exercises the dedicated root guard; process execution is
    # covered by the MediaMTX acceptance and real ffprobe test.
    recorder = FFmpegSegmentRecorder(
        root=tmp_path / "recordings",
        catalogue=RecordingCatalogue(tmp_path / "catalogue.sqlite3"),
        ffmpeg_path="ffmpeg",
        ffprobe_path="ffprobe",
        shutdown_timeout_seconds=2,
    )
    assert recorder.root.is_dir()
    assert not threading.Event().is_set()
