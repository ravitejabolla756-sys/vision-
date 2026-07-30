from __future__ import annotations

import argparse
import json
import os
import secrets
import uuid

from sqlalchemy import func, select
from sqlalchemy.engine import make_url

from app.core.security import hash_secret
from app.db.enums import CameraStatus, DeviceStatus, PairingStatus, UserRole, UserStatus
from app.db.models import Camera, EdgeDevice, Organization, RecordingSegment, Site, User
from app.db.session import get_session_factory

ORGANIZATION_ID = uuid.UUID("10000000-0000-0000-0000-000000000001")
USER_ID = uuid.UUID("11000000-0000-0000-0000-000000000001")
SITE_ID = uuid.UUID("20000000-0000-0000-0000-000000000001")
EDGE_DEVICE_ID = uuid.UUID("30000000-0000-0000-0000-000000000001")
CAMERA_IDS = (
    uuid.UUID("40000000-0000-0000-0000-000000000001"),
    uuid.UUID("40000000-0000-0000-0000-000000000002"),
)

EXPECTED_DATABASE = "visionos_gate2a_acceptance"


def _synthetic_edge_secret() -> str:
    secret = os.getenv("VISIONOS_GATE2A_SYNTHETIC_EDGE_SECRET")
    if not secret:
        raise SystemExit("Set the ephemeral Gate 2A Edge acceptance secret.")
    return secret


def _guard() -> None:
    if os.getenv("VISIONOS_GATE2A_ACCEPTANCE") != "true":
        raise SystemExit("Set VISIONOS_GATE2A_ACCEPTANCE=true for the disposable acceptance run.")
    database_url = os.environ.get("BACKEND_DATABASE_URL", "")
    if make_url(database_url).database != EXPECTED_DATABASE:
        raise SystemExit(f"Acceptance requires the disposable {EXPECTED_DATABASE!r} database.")


def seed() -> dict[str, object]:
    session = get_session_factory()()
    try:
        organization = Organization(
            id=ORGANIZATION_ID,
            name="Gate 2A Synthetic Lab",
            slug="gate-2a-synthetic-lab",
            email="gate2a@example.invalid",
            country="IN",
            timezone="UTC",
            plan="development",
            subscription_status="test",
            camera_limit=2,
        )
        user = User(
            id=USER_ID,
            organization_id=ORGANIZATION_ID,
            email="gate2a-owner@example.invalid",
            password_hash=hash_secret(secrets.token_urlsafe(32)),
            first_name="Gate",
            last_name="TwoA",
            role=UserRole.OWNER,
            status=UserStatus.ACTIVE,
        )
        site = Site(
            id=SITE_ID,
            organization_id=ORGANIZATION_ID,
            name="Synthetic MediaMTX Lab",
            created_by_user_id=USER_ID,
        )
        device = EdgeDevice(
            id=EDGE_DEVICE_ID,
            organization_id=ORGANIZATION_ID,
            name="Synthetic Gate 2A Edge",
            device_identifier="GATE2A-SYNTHETIC-EDGE",
            pairing_status=PairingStatus.PAIRED,
            credential_hash=hash_secret(_synthetic_edge_secret()),
            status=DeviceStatus.ONLINE,
        )
        cameras = [
            Camera(
                id=camera_id,
                organization_id=ORGANIZATION_ID,
                edge_device_id=EDGE_DEVICE_ID,
                site_id=SITE_ID,
                created_by_user_id=USER_ID,
                name=f"Synthetic Camera {index}",
                enabled=True,
                status=CameraStatus.ONLINE,
            )
            for index, camera_id in enumerate(CAMERA_IDS, start=1)
        ]
        session.add_all([organization, user, site, device, *cameras])
        session.commit()
        return {"seeded": True, "camera_count": len(cameras)}
    finally:
        session.close()


def verify(expected_segments: int) -> dict[str, object]:
    session = get_session_factory()()
    try:
        segments = list(
            session.scalars(
                select(RecordingSegment)
                .where(RecordingSegment.organization_id == ORGANIZATION_ID)
                .order_by(RecordingSegment.started_at)
            )
        )
        if len(segments) != expected_segments:
            raise SystemExit(
                f"Expected {expected_segments} synchronized segments, found {len(segments)}."
            )
        if {segment.camera_id for segment in segments} != set(CAMERA_IDS):
            raise SystemExit("Synchronized segment camera ownership did not match the lab.")
        duplicate_locators = session.scalar(
            select(func.count()).select_from(
                select(
                    RecordingSegment.organization_id,
                    RecordingSegment.edge_device_id,
                    RecordingSegment.edge_locator,
                )
                .group_by(
                    RecordingSegment.organization_id,
                    RecordingSegment.edge_device_id,
                    RecordingSegment.edge_locator,
                )
                .having(func.count() > 1)
                .subquery()
            )
        )
        if duplicate_locators:
            raise SystemExit("Duplicate opaque Edge locators were synchronized.")
        return {
            "verified": True,
            "segment_count": len(segments),
            "camera_count": len({segment.camera_id for segment in segments}),
            "duplicate_locator_groups": duplicate_locators,
        }
    finally:
        session.close()


def main() -> int:
    parser = argparse.ArgumentParser()
    subparsers = parser.add_subparsers(dest="command", required=True)
    subparsers.add_parser("seed")
    verify_parser = subparsers.add_parser("verify")
    verify_parser.add_argument("--expected-segments", type=int, required=True)
    args = parser.parse_args()
    _guard()
    result = seed() if args.command == "seed" else verify(args.expected_segments)
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
