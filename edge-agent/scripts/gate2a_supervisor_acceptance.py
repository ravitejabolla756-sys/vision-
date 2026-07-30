from __future__ import annotations

import argparse
import json
import time
import uuid
from pathlib import Path

from pydantic import SecretStr

from visionguard_edge.client import EdgeApiClient
from visionguard_edge.config_cache import (
    CachedCamera,
    CachedRecordingSettings,
    ConfigCacheStore,
    EdgeConfigCache,
)
from visionguard_edge.credentials import (
    InMemoryCameraCredentialStore,
    credential_from_url,
)
from visionguard_edge.identity import DeviceIdentity
from visionguard_edge.recording.catalog import RecordingCatalogue
from visionguard_edge.recording.recorder import FFmpegSegmentRecorder
from visionguard_edge.recording.retention import RecordingRetention
from visionguard_edge.recording.supervisor import RecordingSupervisor
from visionguard_edge.recording.sync import RecordingMetadataSync

ORGANIZATION_ID = uuid.UUID("10000000-0000-0000-0000-000000000001")
SITE_ID = uuid.UUID("20000000-0000-0000-0000-000000000001")
EDGE_DEVICE_ID = uuid.UUID("30000000-0000-0000-0000-000000000001")
CAMERA_ID = uuid.UUID("40000000-0000-0000-0000-000000000002")
RTSP_URL = "rtsp://127.0.0.1:8554/synthetic-2"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-directory", type=Path, required=True)
    parser.add_argument("--duration-seconds", type=int, default=18)
    args = parser.parse_args()
    if not 8 <= args.duration_seconds <= 120:
        raise SystemExit("Supervised acceptance duration must be 8-120 seconds.")
    output = args.output_directory.resolve()
    output.mkdir(parents=True, exist_ok=True)
    cache = ConfigCacheStore(output / "config.json")
    cache.save(
        EdgeConfigCache(
            config_revision=1,
            server_time="2026-07-29T00:00:00Z",
            organization_id=str(ORGANIZATION_ID),
            edge_device_id=str(EDGE_DEVICE_ID),
            cameras=[
                CachedCamera(
                    id=str(CAMERA_ID),
                    site_id=str(SITE_ID),
                    name="Synthetic resilience camera",
                    status="online",
                    recording=CachedRecordingSettings(
                        enabled=True,
                        segment_duration_seconds=3,
                        retention_days=1,
                    ),
                )
            ],
        )
    )
    credentials = InMemoryCameraCredentialStore()
    credentials.set(
        credential_from_url(
            camera_id=CAMERA_ID,
            url=RTSP_URL,
            username=None,
            password=None,
            transport="tcp",
        )
    )
    catalogue = RecordingCatalogue(output / "catalogue.sqlite3")
    recorder = FFmpegSegmentRecorder(
        root=output / "recordings",
        catalogue=catalogue,
        ffmpeg_path="ffmpeg",
        ffprobe_path="ffprobe",
        shutdown_timeout_seconds=5,
    )
    identity = DeviceIdentity(
        device_id=str(EDGE_DEVICE_ID),
        credential=SecretStr(f"{EDGE_DEVICE_ID}.{uuid.uuid4().hex}"),
        heartbeat_interval_seconds=30,
    )
    supervisor = RecordingSupervisor(
        config_cache=cache,
        credential_store=credentials,
        catalogue=catalogue,
        recorder=recorder,
        retention=RecordingRetention(
            root=recorder.root,
            catalogue=catalogue,
            reserve_bytes=0,
            batch_size=20,
        ),
        sync=RecordingMetadataSync(
            identity=identity,
            client=EdgeApiClient(base_url="http://127.0.0.1:9/api/v1", timeout_seconds=0.2),
            catalogue=catalogue,
        ),
        max_cameras=1,
        retry_base_seconds=0.5,
        retry_max_seconds=2,
        shutdown_timeout_seconds=5,
    )
    supervisor.reconcile()
    time.sleep(args.duration_seconds)
    supervisor.shutdown()
    segments = catalogue.list_camera(str(CAMERA_ID))
    gaps = catalogue.list_gaps(camera_id=str(CAMERA_ID))
    print(
        json.dumps(
            {
                "evidence": "synthetic_mediamtx_resilience",
                "available_segments": sum(item.state.value == "AVAILABLE" for item in segments),
                "failed_or_quarantined_segments": sum(
                    item.state.value in {"FAILED", "CORRUPT", "QUARANTINED"} for item in segments
                ),
                "gap_reasons": sorted({str(item["reason"]) for item in gaps}),
                "recovered_gaps": sum(item["recovery_state"] == "RECOVERED" for item in gaps),
                "cloud_sync_backlog": catalogue.stats()["sync_backlog"],
            },
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
