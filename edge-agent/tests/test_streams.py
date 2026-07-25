from __future__ import annotations

import uuid
from pathlib import Path

from pydantic import SecretStr

from visionguard_edge.client import HealthReportResult
from visionguard_edge.config_cache import ConfigCacheStore, EdgeConfigCache
from visionguard_edge.credentials import CameraCredentialInput, InMemoryCameraCredentialStore
from visionguard_edge.identity import DeviceIdentity
from visionguard_edge.rtsp import LocalFrame, ProbeResult, StreamReaderError
from visionguard_edge.streams import BackoffState, CameraStreamManager


class FakeClient:
    def __init__(self) -> None:
        self.reports: list[dict[str, object]] = []

    def submit_camera_health(
        self,
        _identity: DeviceIdentity,
        *,
        reports: list[dict[str, object]],
    ) -> HealthReportResult:
        self.reports.extend(reports)
        return HealthReportResult(accepted_count=len(reports), rejected_count=0, results=[])


class FakeReader:
    def __init__(self, *, fail: str | None = None) -> None:
        self.fail = fail
        self.stopped = False

    def probe(self, _credential: object) -> ProbeResult:
        if self.fail is not None:
            raise StreamReaderError(self.fail)
        return ProbeResult(width=2, height=2, codec="h264", pixel_format="yuv420p", observed_fps=15)

    def start(self, _credential: object, _probe: ProbeResult) -> None:
        if self.fail is not None:
            raise StreamReaderError(self.fail)

    def read_frame(self, camera_id: uuid.UUID, sequence: int) -> LocalFrame:
        return LocalFrame(camera_id, sequence, 1.0, 1.0, 2, 2, "rgb24", b"0" * 12)

    def stop(self) -> None:
        self.stopped = True


def _identity() -> DeviceIdentity:
    return DeviceIdentity(
        device_id="device-1",
        credential=SecretStr("device-1.secret"),
        heartbeat_interval_seconds=30,
    )


def _cache(path: Path, camera_ids: list[uuid.UUID]) -> ConfigCacheStore:
    store = ConfigCacheStore(path)
    cache = EdgeConfigCache.model_validate(
        {
            "config_revision": 1,
            "server_time": "2026-07-13T00:00:00Z",
            "cameras": [
                {"id": str(camera_id), "name": "Gate", "status": "online", "zones": []}
                for camera_id in camera_ids
            ],
        }
    )
    store.save(cache)
    return store


def _credential_store(camera_ids: list[uuid.UUID]) -> InMemoryCameraCredentialStore:
    store = InMemoryCameraCredentialStore()
    for camera_id in camera_ids:
        store.set(
            CameraCredentialInput(
                camera_id=camera_id,
                scheme="rtsp",
                host="camera.local",
                path="/stream",
                transport="tcp",
            )
        )
    return store


def test_backoff_is_exponential_and_resets() -> None:
    backoff = BackoffState(base_seconds=1, max_seconds=10, jitter=lambda: 0)

    assert [backoff.next_delay(), backoff.next_delay(), backoff.next_delay()] == [1, 2, 4]
    backoff.reset()
    assert backoff.next_delay() == 1


def test_manager_reports_missing_credentials_without_starting_stream(tmp_path: Path) -> None:
    camera_id = uuid.uuid4()
    client = FakeClient()
    manager = CameraStreamManager(
        identity=_identity(),
        client=client,  # type: ignore[arg-type]
        config_cache=_cache(tmp_path / "config.json", [camera_id]),
        credential_store=InMemoryCameraCredentialStore(),
        reader_factory=FakeReader,
        max_streams=2,
        backoff_base_seconds=1,
        backoff_max_seconds=10,
        jitter=lambda: 0,
    )

    result = manager.reconcile_once()

    assert result["reports_sent"] == 1
    assert client.reports[0]["status"] == "offline"
    assert client.reports[0]["error_code"] == "credentials_missing"
    assert "rtsp" not in str(client.reports).lower()


def test_manager_reads_frame_and_stops_deactivated_camera(tmp_path: Path) -> None:
    camera_id = uuid.uuid4()
    client = FakeClient()
    config = _cache(tmp_path / "config.json", [camera_id])
    manager = CameraStreamManager(
        identity=_identity(),
        client=client,  # type: ignore[arg-type]
        config_cache=config,
        credential_store=_credential_store([camera_id]),
        reader_factory=FakeReader,
        max_streams=2,
        backoff_base_seconds=1,
        backoff_max_seconds=10,
        jitter=lambda: 0,
    )

    manager.reconcile_once()
    assert camera_id in manager.sessions
    assert manager.sessions[camera_id].frame_buffer.latest() is not None

    config.save(EdgeConfigCache(config_revision=2, server_time="now", cameras=[]))
    manager.reconcile_once()
    assert camera_id not in manager.sessions


def test_manager_applies_stream_limit_and_safe_error(tmp_path: Path) -> None:
    camera_ids = [uuid.uuid4(), uuid.uuid4()]
    client = FakeClient()
    manager = CameraStreamManager(
        identity=_identity(),
        client=client,  # type: ignore[arg-type]
        config_cache=_cache(tmp_path / "config.json", camera_ids),
        credential_store=_credential_store(camera_ids),
        reader_factory=lambda: FakeReader(fail="authentication_failed"),
        max_streams=1,
        backoff_base_seconds=1,
        backoff_max_seconds=10,
        jitter=lambda: 0,
    )

    manager.reconcile_once()

    codes = {str(report.get("error_code")) for report in client.reports}
    assert {"authentication_failed", "stream_limit_exceeded"} <= codes
