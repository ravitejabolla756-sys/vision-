from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.api.routes.edge import (
    get_recording_playback_service as get_edge_recording_playback_service,
)
from app.api.routes.recordings import get_recording_playback_service
from app.core.config import get_settings
from app.db.enums import UserRole
from app.db.models import Clip, RecordingThumbnail, Site
from app.db.session import get_session_factory
from app.services.recordings import RecordingPlaybackService
from app.services.storage import ObjectMetadata
from tests.factories import make_camera
from tests.helpers import add_staff_user, csrf_headers, login, register_owner
from tests.test_edge_pairing import create_pairing_code, edge_headers, pair_device


class FakeRecordingStorage:
    def __init__(self) -> None:
        self.objects: dict[str, ObjectMetadata] = {}
        self.copied: list[tuple[str, str]] = []

    def presigned_put(
        self,
        *,
        key: str,
        content_type: str,
        expires_in_seconds: int,
    ) -> str:
        return f"http://localhost:9000/fake-bucket/{key}?signed=put"

    def presigned_get(self, *, key: str, expires_in_seconds: int) -> str:
        return f"http://localhost:9000/fake-bucket/{key}?signed=get"

    def head_object(self, *, key: str) -> ObjectMetadata:
        return self.objects[key]

    def copy_object_verified(
        self,
        *,
        source_key: str,
        destination_key: str,
        content_type: str,
        expected_size_bytes: int,
        expected_checksum_sha256: str,
    ) -> ObjectMetadata:
        source = self.objects[source_key]
        assert source.size_bytes == expected_size_bytes
        assert source.content_type == content_type
        assert source.checksum == expected_checksum_sha256
        copied = ObjectMetadata(
            size_bytes=expected_size_bytes,
            content_type=content_type,
            checksum=expected_checksum_sha256,
        )
        self.objects[destination_key] = copied
        self.copied.append((source_key, destination_key))
        return copied

    def delete_object(self, *, key: str) -> None:
        self.objects.pop(key, None)


def _install_recording_storage(client: TestClient, storage: FakeRecordingStorage) -> None:
    app = client.app
    assert isinstance(app, FastAPI)

    def override_service() -> RecordingPlaybackService:
        session: Session = get_session_factory()()
        return RecordingPlaybackService(
            session=session,
            settings=get_settings(),
            storage=storage,
        )

    app.dependency_overrides[get_recording_playback_service] = override_service
    app.dependency_overrides[get_edge_recording_playback_service] = override_service


def _setup_recording_camera(
    client: TestClient, *, email: str
) -> tuple[uuid.UUID, uuid.UUID, uuid.UUID, str]:
    owner_id, organization_id = register_owner(client, email=email)
    _, pairing_code = create_pairing_code(client)
    edge_device_id, credential = pair_device(client, pairing_code)
    session: Session = get_session_factory()()
    try:
        site = Site(
            organization_id=organization_id, name="Playback Site", created_by_user_id=owner_id
        )
        session.add(site)
        session.flush()
        camera = make_camera(organization_id, edge_device_id, site_id=site.id)
        session.add(camera)
        session.commit()
        return organization_id, site.id, camera.id, credential
    finally:
        session.close()


def _segment_payload(
    camera_id: uuid.UUID, site_id: uuid.UUID, segment_id: str, start: datetime
) -> dict[str, object]:
    end = start + timedelta(seconds=4)
    return {
        "segments": [
            {
                "edge_segment_id": segment_id,
                "site_id": str(site_id),
                "camera_id": str(camera_id),
                "started_at": start.isoformat(),
                "ended_at": end.isoformat(),
                "duration_ms": 4000,
                "codec": "h264",
                "container": "mp4",
                "width": 320,
                "height": 240,
                "byte_size": 4096,
                "checksum_sha256": "a" * 64,
                "edge_locator": segment_id,
                "status": "available",
                "validation_state": "verified",
                "expires_at": (end + timedelta(days=30)).isoformat(),
            }
        ]
    }


def _ingest_segment(
    client: TestClient,
    credential: str,
    camera_id: uuid.UUID,
    site_id: uuid.UUID,
    segment_id: str,
    start: datetime,
) -> None:
    response = client.post(
        "/api/v1/edge/recording-segments",
        headers=edge_headers(credential),
        json=_segment_payload(camera_id, site_id, segment_id, start),
    )
    assert response.status_code == 200


def test_timeline_returns_real_intervals_and_explicit_gaps(
    client: TestClient, app_schema: None
) -> None:
    _, site_id, camera_id, credential = _setup_recording_camera(
        client, email="timeline-owner@example.com"
    )
    start = datetime(2026, 7, 30, 8, 0, tzinfo=UTC)
    _ingest_segment(client, credential, camera_id, site_id, "segment-gap-a", start)
    _ingest_segment(
        client, credential, camera_id, site_id, "segment-gap-b", start + timedelta(seconds=8)
    )

    response = client.get(
        f"/api/v1/cameras/{camera_id}/timeline-availability",
        params={
            "from_time": start.isoformat(),
            "to_time": (start + timedelta(seconds=12)).isoformat(),
        },
    )

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["availability"] == "partial"
    assert len(data["intervals"]) == 2
    assert data["gaps"][0]["started_at"].startswith("2026-07-30T08:00:04")
    assert data["gaps"][0]["reason"] == "not_recorded"
    assert data["permissions"]["can_view_recordings"] is True


def test_playback_job_requires_complete_coverage_and_is_idempotent(
    client: TestClient, app_schema: None
) -> None:
    _, site_id, camera_id, credential = _setup_recording_camera(
        client, email="playback-owner@example.com"
    )
    start = datetime(2026, 7, 30, 9, 0, tzinfo=UTC)
    _ingest_segment(client, credential, camera_id, site_id, "segment-cover", start)
    body = {
        "camera_id": str(camera_id),
        "idempotency_key": "playback-key-001",
        "started_at": start.isoformat(),
        "ended_at": (start + timedelta(seconds=4)).isoformat(),
        "package_format": "mp4",
    }

    first = client.post(
        f"/api/v1/cameras/{camera_id}/playback-jobs", headers=csrf_headers(client), json=body
    )
    second = client.post(
        f"/api/v1/cameras/{camera_id}/playback-jobs", headers=csrf_headers(client), json=body
    )
    gap_body = body | {
        "idempotency_key": "playback-key-002",
        "ended_at": (start + timedelta(seconds=6)).isoformat(),
    }
    gap = client.post(
        f"/api/v1/cameras/{camera_id}/playback-jobs", headers=csrf_headers(client), json=gap_body
    )

    assert first.status_code == 202
    assert second.status_code == 202
    assert first.json()["data"]["id"] == second.json()["data"]["id"]
    assert gap.status_code == 409
    assert gap.json()["error"]["code"] == "PLAYBACK_RANGE_HAS_GAPS"


def test_edge_job_poll_state_complete_and_private_access(
    client: TestClient, app_schema: None
) -> None:
    _, site_id, camera_id, credential = _setup_recording_camera(
        client, email="edge-job-owner@example.com"
    )
    start = datetime(2026, 7, 30, 10, 0, tzinfo=UTC)
    _ingest_segment(client, credential, camera_id, site_id, "segment-edge", start)
    create = client.post(
        f"/api/v1/cameras/{camera_id}/playback-jobs",
        headers=csrf_headers(client),
        json={
            "camera_id": str(camera_id),
            "idempotency_key": "playback-key-003",
            "started_at": start.isoformat(),
            "ended_at": (start + timedelta(seconds=4)).isoformat(),
            "package_format": "mp4",
        },
    )
    job_id = create.json()["data"]["id"]

    listed = client.get("/api/v1/edge/recording-media-jobs", headers=edge_headers(credential))
    claim = client.post(
        f"/api/v1/edge/recording-media-jobs/{job_id}/state",
        headers=edge_headers(credential),
        json={"status": "CLAIMED"},
    )
    complete = client.post(
        f"/api/v1/edge/recording-media-jobs/{job_id}/complete",
        headers=edge_headers(credential),
        json={"content_type": "video/mp4", "size_bytes": 1234, "checksum_sha256": "b" * 64},
    )
    ready = client.get(f"/api/v1/playback-jobs/{job_id}")

    assert listed.status_code == 200
    assert listed.json()["data"]["jobs"][0]["source_segments"][0]["edge_locator"] == "segment-edge"
    assert claim.status_code == 200
    assert complete.status_code == 200
    assert complete.json()["data"]["status"] == "READY"
    assert ready.json()["data"]["access_url"]
    assert "localhost:9000" in ready.json()["data"]["access_url"]


def test_edge_playback_job_repeated_claim_is_idempotent(
    client: TestClient, app_schema: None
) -> None:
    _, site_id, camera_id, credential = _setup_recording_camera(
        client, email="edge-job-reclaim@example.com"
    )
    start = datetime(2026, 7, 30, 10, 5, tzinfo=UTC)
    _ingest_segment(client, credential, camera_id, site_id, "segment-edge-reclaim", start)
    create = client.post(
        f"/api/v1/cameras/{camera_id}/playback-jobs",
        headers=csrf_headers(client),
        json={
            "camera_id": str(camera_id),
            "idempotency_key": "playback-key-004",
            "started_at": start.isoformat(),
            "ended_at": (start + timedelta(seconds=4)).isoformat(),
            "package_format": "mp4",
        },
    )
    job_id = create.json()["data"]["id"]

    first_claim = client.post(
        f"/api/v1/edge/recording-media-jobs/{job_id}/state",
        headers=edge_headers(credential),
        json={"status": "CLAIMED"},
    )
    second_claim = client.post(
        f"/api/v1/edge/recording-media-jobs/{job_id}/state",
        headers=edge_headers(credential),
        json={"status": "CLAIMED"},
    )
    preparing = client.post(
        f"/api/v1/edge/recording-media-jobs/{job_id}/state",
        headers=edge_headers(credential),
        json={"status": "PREPARING"},
    )

    assert first_claim.status_code == 200
    assert second_claim.status_code == 200
    assert second_claim.json()["data"]["status"] == "CLAIMED"
    assert preparing.status_code == 200
    assert preparing.json()["data"]["status"] == "PREPARING"


def test_edge_thumbnail_job_poll_state_complete_and_private_access(
    client: TestClient, app_schema: None
) -> None:
    _, site_id, camera_id, credential = _setup_recording_camera(
        client, email="thumbnail-owner@example.com"
    )
    start = datetime(2026, 7, 30, 10, 30, tzinfo=UTC)
    _ingest_segment(client, credential, camera_id, site_id, "segment-thumbnail", start)
    create = client.post(
        "/api/v1/recording-thumbnails",
        headers=csrf_headers(client),
        json={
            "camera_id": str(camera_id),
            "from_time": start.isoformat(),
            "to_time": (start + timedelta(seconds=4)).isoformat(),
            "interval_seconds": 60,
            "width": 160,
            "height": 90,
        },
    )
    thumbnail_id = create.json()["data"][0]["id"]

    listed = client.get("/api/v1/edge/recording-media-jobs", headers=edge_headers(credential))
    claim = client.post(
        f"/api/v1/edge/recording-media-jobs/{thumbnail_id}/state",
        headers=edge_headers(credential),
        json={"status": "CLAIMED"},
    )
    preparing = client.post(
        f"/api/v1/edge/recording-media-jobs/{thumbnail_id}/state",
        headers=edge_headers(credential),
        json={"status": "PREPARING"},
    )
    complete = client.post(
        f"/api/v1/edge/recording-media-jobs/{thumbnail_id}/complete",
        headers=edge_headers(credential),
        json={"content_type": "image/jpeg", "size_bytes": 321, "checksum_sha256": "d" * 64},
    )
    repeated_create = client.post(
        "/api/v1/recording-thumbnails",
        headers=csrf_headers(client),
        json={
            "camera_id": str(camera_id),
            "from_time": start.isoformat(),
            "to_time": (start + timedelta(seconds=4)).isoformat(),
            "interval_seconds": 60,
            "width": 160,
            "height": 90,
        },
    )

    assert create.status_code == 202
    assert listed.status_code == 200
    job = listed.json()["data"]["jobs"][0]
    assert job["job_id"] == thumbnail_id
    assert job["job_type"] == "thumbnail"
    assert job["content_type"] == "image/jpeg"
    assert job["width"] == 160
    assert job["height"] == 90
    assert job["source_segments"][0]["edge_locator"] == "segment-thumbnail"
    assert claim.status_code == 200
    assert claim.json()["data"]["status"] == "CLAIMED"
    assert preparing.status_code == 200
    assert preparing.json()["data"]["status"] == "CLAIMED"
    assert complete.status_code == 200
    assert complete.json()["data"]["status"] == "READY"
    assert complete.json()["data"]["access_url"] is not None
    repeated_data = repeated_create.json()["data"]
    assert len(repeated_data) == 1
    assert repeated_data[0]["access_url"] is not None


def test_thumbnail_request_deduplicates_segments_in_same_minute_bucket(
    client: TestClient, app_schema: None
) -> None:
    _, site_id, camera_id, credential = _setup_recording_camera(
        client, email="thumbnail-bucket-owner@example.com"
    )
    start = datetime(2026, 7, 30, 10, 41, 47, tzinfo=UTC)
    _ingest_segment(client, credential, camera_id, site_id, "segment-thumbnail-a", start)
    _ingest_segment(
        client,
        credential,
        camera_id,
        site_id,
        "segment-thumbnail-b",
        start + timedelta(seconds=5),
    )

    create = client.post(
        "/api/v1/recording-thumbnails",
        headers=csrf_headers(client),
        json={
            "camera_id": str(camera_id),
            "from_time": start.isoformat(),
            "to_time": (start + timedelta(seconds=9)).isoformat(),
            "interval_seconds": 60,
            "width": 160,
            "height": 90,
        },
    )

    assert create.status_code == 202
    data = create.json()["data"]
    assert len(data) == 1
    assert data[0]["status"] == "REQUESTED"

    session: Session = get_session_factory()()
    try:
        thumbnails = (
            session.query(RecordingThumbnail)
            .filter(
                RecordingThumbnail.camera_id == camera_id,
            )
            .all()
        )
    finally:
        session.close()
    assert len(thumbnails) == 1
    assert thumbnails[0].bucket_started_at.replace(tzinfo=UTC) == start.replace(
        second=0, microsecond=0
    )


def test_viewer_cannot_create_evidence_archive(client: TestClient, app_schema: None) -> None:
    organization_id, site_id, camera_id, _ = _setup_recording_camera(
        client, email="evidence-owner@example.com"
    )
    viewer_id = add_staff_user(
        organization_id,
        email="viewer-recording@example.com",
        role=UserRole.VIEWER,
    )
    session: Session = get_session_factory()()
    try:
        clip = Clip(
            organization_id=organization_id,
            camera_id=camera_id,
            requested_by_user_id=viewer_id,
            title="Ready clip",
            started_at=datetime(2026, 7, 30, 11, 0, tzinfo=UTC),
            ended_at=datetime(2026, 7, 30, 11, 0, 4, tzinfo=UTC),
            status="ready",
            storage_key=f"{organization_id}/clips/ready.mp4",
            content_type="video/mp4",
            size_bytes=100,
            checksum_sha256="c" * 64,
        )
        session.add(clip)
        session.commit()
        clip_id = clip.id
    finally:
        session.close()

    login(client, email="viewer-recording@example.com")
    response = client.post(
        "/api/v1/evidence-archives",
        headers=csrf_headers(client),
        json={"clip_id": str(clip_id)},
    )
    assert response.status_code == 403


def test_clip_export_job_edge_complete_evidence_and_idempotency(
    client: TestClient, app_schema: None
) -> None:
    storage = FakeRecordingStorage()
    _install_recording_storage(client, storage)
    organization_id, site_id, camera_id, credential = _setup_recording_camera(
        client, email="clip-export-owner@example.com"
    )
    start = datetime(2026, 7, 30, 12, 0, tzinfo=UTC)
    _ingest_segment(client, credential, camera_id, site_id, "segment-export-a", start)
    _ingest_segment(
        client,
        credential,
        camera_id,
        site_id,
        "segment-export-b",
        start + timedelta(seconds=8),
    )
    body = {
        "camera_id": str(camera_id),
        "idempotency_key": "clip-export-key-001",
        "title": "Boundary export",
        "started_at": start.isoformat(),
        "ended_at": (start + timedelta(seconds=12)).isoformat(),
    }

    create = client.post(
        f"/api/v1/cameras/{camera_id}/clip-export-jobs",
        headers=csrf_headers(client),
        json=body,
    )
    repeat = client.post(
        f"/api/v1/cameras/{camera_id}/clip-export-jobs",
        headers=csrf_headers(client),
        json=body,
    )
    job_id = create.json()["data"]["id"]
    listed = client.get("/api/v1/edge/recording-media-jobs", headers=edge_headers(credential))
    job = next(item for item in listed.json()["data"]["jobs"] if item["job_id"] == job_id)
    storage.objects[job["storage_key"]] = ObjectMetadata(
        size_bytes=2048,
        content_type="video/mp4",
        checksum="e" * 64,
    )
    claim = client.post(
        f"/api/v1/edge/recording-media-jobs/{job_id}/state",
        headers=edge_headers(credential),
        json={"status": "CLAIMED"},
    )
    complete = client.post(
        f"/api/v1/edge/recording-media-jobs/{job_id}/complete",
        headers=edge_headers(credential),
        json={"content_type": "video/mp4", "size_bytes": 2048, "checksum_sha256": "e" * 64},
    )
    ready = client.get(f"/api/v1/clip-export-jobs/{job_id}")
    clip_id = ready.json()["data"]["output_clip_id"]
    evidence = client.post(
        "/api/v1/evidence-archives",
        headers=csrf_headers(client),
        json={"clip_id": clip_id},
    )

    assert create.status_code == 202
    assert repeat.status_code == 202
    assert create.json()["data"]["id"] == repeat.json()["data"]["id"]
    assert listed.status_code == 200
    assert job["job_type"] == "clip_export"
    assert [item["edge_locator"] for item in job["source_segments"]] == [
        "segment-export-a",
        "segment-export-b",
    ]
    assert claim.status_code == 200
    assert claim.json()["data"]["status"] == "running"
    assert complete.status_code == 200
    assert complete.json()["data"]["status"] == "completed"
    assert ready.json()["data"]["output_clip"]["access_url"] is not None
    assert evidence.status_code == 201
    assert evidence.json()["data"]["status"] == "AVAILABLE"
    assert evidence.json()["data"]["checksum_sha256"] == "e" * 64
    assert storage.copied == [(job["storage_key"], f"{organization_id}/evidence/{clip_id}.mp4")]


def test_viewer_cannot_create_clip_export_job(client: TestClient, app_schema: None) -> None:
    organization_id, site_id, camera_id, credential = _setup_recording_camera(
        client, email="clip-export-viewer-owner@example.com"
    )
    add_staff_user(
        organization_id,
        email="viewer-export@example.com",
        role=UserRole.VIEWER,
    )
    start = datetime(2026, 7, 30, 13, 0, tzinfo=UTC)
    _ingest_segment(client, credential, camera_id, site_id, "segment-viewer-export", start)

    login(client, email="viewer-export@example.com")
    response = client.post(
        f"/api/v1/cameras/{camera_id}/clip-export-jobs",
        headers=csrf_headers(client),
        json={
            "camera_id": str(camera_id),
            "idempotency_key": "viewer-export-key-001",
            "started_at": start.isoformat(),
            "ended_at": (start + timedelta(seconds=4)).isoformat(),
        },
    )

    assert response.status_code == 403
