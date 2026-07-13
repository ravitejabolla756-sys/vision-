from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from app.core.config import get_settings
from app.core.security import generate_development_password, hash_secret
from app.db.enums import (
    CameraStatus,
    DeviceStatus,
    EventSeverity,
    EventStatus,
    EventType,
    PairingStatus,
    UserRole,
    UserStatus,
    ZoneType,
)
from app.db.models import (
    AlertRule,
    AlertRuleCamera,
    AlertRuleRecipient,
    AlertRuleZone,
    Camera,
    EdgeDevice,
    Event,
    Organization,
    User,
    Zone,
)
from app.db.session import get_engine, get_session_factory


@dataclass(slots=True)
class SeedResult:
    organization_slug: str
    owner_email: str
    owner_password: str
    edge_device_identifier: str


def seed_database() -> SeedResult:
    settings = get_settings()
    session = get_session_factory()()
    try:
        existing_org = session.scalar(
            select(Organization).where(Organization.slug == "demo-school")
        )
        if existing_org is not None:
            owner = session.scalar(
                select(User).where(
                    User.organization_id == existing_org.id,
                    User.role == UserRole.OWNER,
                )
            )
            password = settings.seed_owner_password or "already-seeded-check-environment"
            result = SeedResult(
                organization_slug=existing_org.slug,
                owner_email=owner.email if owner is not None else settings.seed_owner_email,
                owner_password=password,
                edge_device_identifier="EDGE-DEMO-001",
            )
            print(json.dumps(asdict(result)))
            return result

        owner_password = settings.seed_owner_password or generate_development_password()
        organization = Organization(
            name="VisionGuard Demo School",
            slug="demo-school",
            email="school-admin@demo.visionguard.local",
            city="Hyderabad",
            state="Telangana",
            country="IN",
            timezone="Asia/Kolkata",
            plan="pilot",
            subscription_status="active",
            camera_limit=8,
        )
        session.add(organization)
        session.flush()

        owner = User(
            organization_id=organization.id,
            email=settings.seed_owner_email,
            password_hash=hash_secret(owner_password),
            first_name="Demo",
            last_name="Owner",
            role=UserRole.OWNER,
            status=UserStatus.ACTIVE,
            email_verified_at=datetime.now(UTC),
        )
        session.add(owner)
        session.flush()

        edge_device = EdgeDevice(
            organization_id=organization.id,
            name="Main Edge Device",
            device_identifier="EDGE-DEMO-001",
            pairing_code_hash=hash_secret("demo-pairing-code"),
            pairing_code_expires_at=datetime.now(UTC) + timedelta(minutes=30),
            pairing_status=PairingStatus.PAIRED,
            credential_hash=hash_secret("demo-edge-credential"),
            software_version="0.1.0",
            status=DeviceStatus.ONLINE,
            last_heartbeat_at=datetime.now(UTC),
            paired_at=datetime.now(UTC),
        )
        session.add(edge_device)
        session.flush()

        gate_camera = Camera(
            organization_id=organization.id,
            edge_device_id=edge_device.id,
            name="Front Gate",
            location="Gate A",
            manufacturer="DemoCam",
            model="DC-100",
            connection_type="rtsp",
            encrypted_connection_config="enc::front-gate-config",
            status=CameraStatus.ONLINE,
            last_heartbeat_at=datetime.now(UTC),
            resolution_width=1920,
            resolution_height=1080,
            recording_fps=25,
            inference_fps=5,
        )
        hall_camera = Camera(
            organization_id=organization.id,
            edge_device_id=edge_device.id,
            name="Main Hall",
            location="Academic Block",
            manufacturer="DemoCam",
            model="DC-200",
            connection_type="rtsp",
            encrypted_connection_config="enc::main-hall-config",
            status=CameraStatus.ONLINE,
            last_heartbeat_at=datetime.now(UTC),
            resolution_width=1280,
            resolution_height=720,
            recording_fps=20,
            inference_fps=4,
        )
        session.add_all([gate_camera, hall_camera])
        session.flush()

        restricted_zone = Zone(
            organization_id=organization.id,
            camera_id=gate_camera.id,
            name="Staff Entrance",
            zone_type=ZoneType.RESTRICTED,
            normalized_polygon=[{"x": 0.1, "y": 0.1}, {"x": 0.3, "y": 0.1}, {"x": 0.3, "y": 0.4}],
            intrusion_enabled=True,
            crowd_enabled=False,
        )
        crowd_zone = Zone(
            organization_id=organization.id,
            camera_id=hall_camera.id,
            name="Assembly Area",
            zone_type=ZoneType.CROWD,
            normalized_polygon=[{"x": 0.2, "y": 0.2}, {"x": 0.8, "y": 0.2}, {"x": 0.8, "y": 0.7}],
            intrusion_enabled=False,
            crowd_enabled=True,
            crowd_threshold=35,
        )
        session.add_all([restricted_zone, crowd_zone])
        session.flush()

        events = [
            Event(
                organization_id=organization.id,
                camera_id=gate_camera.id,
                zone_id=restricted_zone.id,
                edge_event_id="evt-edge-001",
                event_type=EventType.INTRUSION,
                severity=EventSeverity.HIGH,
                confidence=0.94,
                status=EventStatus.ACTIVE,
                occurred_at=datetime.now(UTC) - timedelta(minutes=10),
                edge_received_at=datetime.now(UTC) - timedelta(minutes=10),
                cloud_received_at=datetime.now(UTC) - timedelta(minutes=9),
            ),
            Event(
                organization_id=organization.id,
                camera_id=hall_camera.id,
                zone_id=crowd_zone.id,
                edge_event_id="evt-edge-002",
                event_type=EventType.CROWD,
                severity=EventSeverity.MEDIUM,
                confidence=0.88,
                status=EventStatus.ACKNOWLEDGED,
                occurred_at=datetime.now(UTC) - timedelta(minutes=6),
                edge_received_at=datetime.now(UTC) - timedelta(minutes=6),
                cloud_received_at=datetime.now(UTC) - timedelta(minutes=5),
                acknowledged_by_user_id=owner.id,
                acknowledged_at=datetime.now(UTC) - timedelta(minutes=5),
            ),
            Event(
                organization_id=organization.id,
                camera_id=hall_camera.id,
                zone_id=None,
                edge_event_id="evt-edge-003",
                event_type=EventType.CAMERA_ONLINE,
                severity=EventSeverity.LOW,
                confidence=1.0,
                status=EventStatus.RESOLVED,
                occurred_at=datetime.now(UTC) - timedelta(minutes=2),
                edge_received_at=datetime.now(UTC) - timedelta(minutes=2),
                cloud_received_at=datetime.now(UTC) - timedelta(minutes=2),
                resolved_by_user_id=owner.id,
                resolved_at=datetime.now(UTC) - timedelta(minutes=1),
                resolution_reason="connectivity-restored",
            ),
        ]
        session.add_all(events)
        session.flush()

        alert_rule = AlertRule(
            organization_id=organization.id,
            name="Restricted zone escalation",
            event_type=EventType.INTRUSION,
            minimum_confidence=0.8,
            cooldown_seconds=120,
            enabled=True,
            channel_in_app=True,
            channel_email=False,
            created_by_user_id=owner.id,
            updated_by_user_id=owner.id,
        )
        session.add(alert_rule)
        session.flush()

        session.add_all(
            [
                AlertRuleCamera(alert_rule_id=alert_rule.id, camera_id=gate_camera.id),
                AlertRuleZone(alert_rule_id=alert_rule.id, zone_id=restricted_zone.id),
                AlertRuleRecipient(alert_rule_id=alert_rule.id, user_id=owner.id),
            ]
        )

        session.commit()

        result = SeedResult(
            organization_slug=organization.slug,
            owner_email=owner.email,
            owner_password=owner_password,
            edge_device_identifier=edge_device.device_identifier,
        )
        print(json.dumps(asdict(result)))
        return result
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def reset_database(force: bool) -> None:
    settings = get_settings()
    if settings.environment != "development" or not settings.dev_reset_allowed:
        raise RuntimeError("Database reset is restricted to development mode.")
    if not force:
        raise RuntimeError("Database reset requires --force.")

    from app.db.base import Base

    engine = get_engine()
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    print(json.dumps({"status": "reset", "database_url": settings.database_url}))
