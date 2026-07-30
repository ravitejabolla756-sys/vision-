from __future__ import annotations

import argparse
import json
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path

from visionguard_edge.credentials import InMemoryCameraCredentialStore, credential_from_url
from visionguard_edge.recording.catalog import RecordingCatalogue
from visionguard_edge.recording.models import CameraRecordingSpec
from visionguard_edge.recording.recorder import FFmpegSegmentRecorder

ORGANIZATION_ID = uuid.UUID("10000000-0000-0000-0000-000000000001")
SITE_ID = uuid.UUID("20000000-0000-0000-0000-000000000001")
EDGE_DEVICE_ID = uuid.UUID("30000000-0000-0000-0000-000000000001")
CAMERAS = (
    (
        uuid.UUID("40000000-0000-0000-0000-000000000001"),
        "rtsp://127.0.0.1:8554/synthetic",
    ),
    (
        uuid.UUID("40000000-0000-0000-0000-000000000002"),
        "rtsp://127.0.0.1:8554/synthetic-2",
    ),
)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-directory", type=Path, required=True)
    parser.add_argument("--segments-per-camera", type=int, default=2)
    parser.add_argument("--segment-seconds", type=int, default=3)
    args = parser.parse_args()
    if args.segments_per_camera < 1 or not 2 <= args.segment_seconds <= 30:
        raise SystemExit("Acceptance bounds are invalid.")

    output = args.output_directory.resolve()
    output.mkdir(parents=True, exist_ok=True)
    catalogue = RecordingCatalogue(output / "catalogue.sqlite3")
    recorder = FFmpegSegmentRecorder(
        root=output / "recordings",
        catalogue=catalogue,
        ffmpeg_path="ffmpeg",
        ffprobe_path="ffprobe",
        shutdown_timeout_seconds=5,
    )
    stop = threading.Event()

    def record_camera(camera_id: uuid.UUID, url: str) -> list[str]:
        spec = CameraRecordingSpec(
            organization_id=ORGANIZATION_ID,
            site_id=SITE_ID,
            edge_device_id=EDGE_DEVICE_ID,
            camera_id=camera_id,
            segment_duration_seconds=args.segment_seconds,
            retention_days=1,
        )
        credential_store = InMemoryCameraCredentialStore()
        credential_store.set(
            credential_from_url(
                camera_id=camera_id,
                url=url,
                username=None,
                password=None,
                transport="tcp",
            )
        )
        credential = credential_store.get(camera_id)
        return [
            recorder.record_one(spec=spec, credential=credential, stop_event=stop)
            for _ in range(args.segments_per_camera)
        ]

    started = datetime.now(UTC)
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(record_camera, camera_id, url) for camera_id, url in CAMERAS]
        segment_ids = [segment_id for future in futures for segment_id in future.result()]
    records = [
        item
        for camera_id, _ in CAMERAS
        for item in catalogue.list_camera(str(camera_id))
        if item.segment_id in segment_ids
    ]
    print(
        json.dumps(
            {
                "evidence": "synthetic_mediamtx",
                "camera_count": len(CAMERAS),
                "segment_count": len(records),
                "elapsed_seconds": round((datetime.now(UTC) - started).total_seconds(), 3),
                "segments": [
                    {
                        "segment_id": item.segment_id,
                        "camera_id": item.camera_id,
                        "duration_ms": item.duration_ms,
                        "codec": item.codec,
                        "container": item.container,
                        "resolution": [item.width, item.height],
                        "byte_size": item.byte_size,
                        "checksum_length": len(item.checksum_sha256 or ""),
                        "state": item.state.value,
                        "validation": item.validation_state.value,
                    }
                    for item in records
                ],
            },
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
