from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import RecordingSegment, Site
from app.db.session import get_session_factory
from tests.factories import make_camera, make_edge_device, make_organization, make_user
from tests.helpers import register_owner
from tests.test_edge_pairing import create_pairing_code, edge_headers, pair_device


def _payload(camera_id: uuid.UUID, site_id: uuid.UUID, segment_id: str) -> dict[str, object]:
    started = datetime(2026, 7, 29, 12, 0, tzinfo=UTC)
    ended = started + timedelta(seconds=4)
    return {
        "segments": [
            {
                "edge_segment_id": segment_id,
                "site_id": str(site_id),
                "camera_id": str(camera_id),
                "started_at": started.isoformat(),
                "ended_at": ended.isoformat(),
                "duration_ms": 4000,
                "codec": "h264",
                "container": "mp4",
                "width": 320,
                "height": 240,
                "byte_size": 4096,
                "checksum_sha256": "a" * 64,
                "edge_locator": f"{camera_id}/2026/07/29/{segment_id}.mp4",
                "status": "available",
                "validation_state": "verified",
                "expires_at": (ended + timedelta(days=30)).isoformat(),
            }
        ]
    }


def test_edge_recording_ingestion_is_authenticated_idempotent_and_safe(
    client: TestClient,
    app_schema: None,
) -> None:
    owner_id, organization_id = register_owner(client, email="recording-owner@example.com")
    _, pairing_code = create_pairing_code(client)
    edge_device_id, credential = pair_device(client, pairing_code)
    session: Session = get_session_factory()()
    try:
        site = Site(
            organization_id=organization_id,
            name="Recording Site",
            created_by_user_id=owner_id,
        )
        session.add(site)
        session.flush()
        camera = make_camera(
            organization_id,
            edge_device_id,
            site_id=site.id,
        )
        session.add(camera)
        session.commit()
        camera_id = camera.id
        site_id = site.id
    finally:
        session.close()

    payload = _payload(camera_id, site_id, "segment-safe-0001")
    missing_auth = client.post("/api/v1/edge/recording-segments", json=payload)
    first = client.post(
        "/api/v1/edge/recording-segments",
        headers=edge_headers(credential),
        json=payload,
    )
    duplicate = client.post(
        "/api/v1/edge/recording-segments",
        headers=edge_headers(credential),
        json=payload,
    )
    unsafe = _payload(camera_id, site_id, "segment-safe-0002")
    unsafe["segments"][0]["absolute_path"] = "C:\\private\\camera.mp4"  # type: ignore[index]
    unsafe_response = client.post(
        "/api/v1/edge/recording-segments",
        headers=edge_headers(credential),
        json=unsafe,
    )

    assert missing_auth.status_code == 401
    assert first.status_code == 200
    assert first.json()["data"]["accepted_count"] == 1
    assert duplicate.status_code == 200
    assert duplicate.json()["data"]["duplicate_count"] == 1
    assert unsafe_response.status_code == 422

    traversal = _payload(camera_id, site_id, "segment-safe-0003")
    traversal["segments"][0]["edge_locator"] = "../private/segment-safe-0003.mp4"  # type: ignore[index]
    traversal_response = client.post(
        "/api/v1/edge/recording-segments",
        headers=edge_headers(credential),
        json=traversal,
    )
    assert traversal_response.status_code == 422

    session = get_session_factory()()
    try:
        rows = list(session.scalars(select(RecordingSegment)))
        assert len(rows) == 1
        assert rows[0].organization_id == organization_id
        assert rows[0].site_id == site_id
        assert rows[0].edge_locator == f"{camera_id}/2026/07/29/segment-safe-0001.mp4"
    finally:
        session.close()


def test_recording_ingestion_rejects_cross_tenant_camera(
    client: TestClient,
    app_schema: None,
) -> None:
    _, organization_id = register_owner(client, email="recording-tenant@example.com")
    _, pairing_code = create_pairing_code(client)
    _, credential = pair_device(client, pairing_code)
    session: Session = get_session_factory()()
    try:
        other_org = make_organization()
        session.add(other_org)
        session.flush()
        other_user = make_user(other_org.id)
        session.add(other_user)
        session.flush()
        other_site = Site(
            organization_id=other_org.id,
            name="Other Site",
            created_by_user_id=other_user.id,
        )
        other_edge = make_edge_device(other_org.id)
        session.add_all([other_site, other_edge])
        session.flush()
        other_camera = make_camera(
            other_org.id,
            other_edge.id,
            site_id=other_site.id,
        )
        session.add(other_camera)
        session.commit()
        payload = _payload(other_camera.id, other_site.id, "segment-cross-tenant")
    finally:
        session.close()

    response = client.post(
        "/api/v1/edge/recording-segments",
        headers=edge_headers(credential),
        json=payload,
    )
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "RECORDING_CAMERA_NOT_ASSIGNED"
