from __future__ import annotations

import hashlib
import json
import uuid
from datetime import UTC, datetime
from pathlib import Path

import pytest

from visionguard_edge.demo import (
    DemoManifestError,
    demo_event_payload,
    load_approved_demo_manifest,
)


def _manifest(tmp_path: Path, *, checksum: str | None = None) -> Path:
    video = tmp_path / "approved.mp4"
    video.write_bytes(b"licensed-demo-video")
    snapshot = tmp_path / "event.jpg"
    snapshot.write_bytes(b"approved-snapshot")
    payload = {
        "version": 1,
        "asset_id": "school-entry-approved-v1",
        "video_path": video.name,
        "video_sha256": checksum or hashlib.sha256(video.read_bytes()).hexdigest(),
        "license": "Customer-owned test footage approval",
        "approval_reference": "pilot-approval-2026-07",
        "events": [
            {
                "offset_seconds": 2.5,
                "event_type": "person",
                "confidence": 0.88,
                "person_count": 3,
                "vehicle_count": 2,
                "detection_pack": "person_counting",
                "model_version": "approved-model-v1",
                "snapshot_path": snapshot.name,
            }
        ],
    }
    path = tmp_path / "manifest.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


def test_approved_demo_manifest_and_safe_payload(tmp_path: Path) -> None:
    loaded = load_approved_demo_manifest(_manifest(tmp_path))
    session_id = uuid.UUID("aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa")
    camera_id = uuid.UUID("bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb")

    payload = demo_event_payload(
        demo_session_id=session_id,
        camera_id=camera_id,
        approved_asset_id=loaded.manifest.asset_id,
        event=loaded.manifest.events[0],
        event_index=0,
        started_at=datetime(2026, 7, 26, tzinfo=UTC),
    )

    assert loaded.manifest.asset_id == "school-entry-approved-v1"
    assert payload["edge_event_id"] == f"demo-{session_id}-0"
    assert payload["person_count"] == 3
    assert payload["metadata"] == {
        "simulated": True,
        "source": "approved_demo_video",
        "approved_demo_asset_id": "school-entry-approved-v1",
        "detection_pack": "person_counting",
        "vehicle_count": 2,
        "model_version": "approved-model-v1",
    }
    assert "video_path" not in payload
    assert "license" not in payload


def test_demo_manifest_rejects_unapproved_checksum(tmp_path: Path) -> None:
    with pytest.raises(DemoManifestError, match="checksum"):
        load_approved_demo_manifest(_manifest(tmp_path, checksum="0" * 64))


def test_demo_manifest_rejects_evidence_outside_directory(tmp_path: Path) -> None:
    manifest_path = _manifest(tmp_path)
    payload = json.loads(manifest_path.read_text(encoding="utf-8"))
    payload["events"][0]["snapshot_path"] = "../identity.jpg"
    manifest_path.write_text(json.dumps(payload), encoding="utf-8")

    with pytest.raises(DemoManifestError, match="inside"):
        load_approved_demo_manifest(manifest_path)
