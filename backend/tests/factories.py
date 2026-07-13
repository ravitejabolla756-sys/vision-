from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import uuid4

from app.core.security import hash_secret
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
    AlertRuleZone,
    Camera,
    CameraHealthReport,
    EdgeDevice,
    Event,
    MetricBucket,
    Organization,
    RefreshToken,
    StaffInvitation,
    User,
    Zone,
)


def make_organization(**overrides: object) -> Organization:
    values = {
        "name": "Acme School",
        "slug": f"acme-{uuid4().hex[:8]}",
        "email": "ops@acme.local",
        "country": "IN",
        "timezone": "Asia/Kolkata",
        "plan": "starter",
        "subscription_status": "trial",
        "camera_limit": 4,
    }
    values.update(overrides)
    return Organization(**values)


def make_user(organization_id: object, **overrides: object) -> User:
    values = {
        "organization_id": organization_id,
        "email": f"user-{uuid4().hex[:6]}@acme.local",
        "password_hash": hash_secret("password"),
        "first_name": "Test",
        "last_name": "User",
        "role": UserRole.ADMIN,
        "status": UserStatus.ACTIVE,
    }
    values.update(overrides)
    return User(**values)


def make_refresh_token(user_id: object, **overrides: object) -> RefreshToken:
    values = {
        "user_id": user_id,
        "token_hash": hash_secret("refresh-token"),
        "token_family": uuid4(),
        "expires_at": datetime.now(UTC),
    }
    values.update(overrides)
    return RefreshToken(**values)


def make_staff_invitation(
    organization_id: object, invited_by_user_id: object, **overrides: object
) -> StaffInvitation:
    values = {
        "organization_id": organization_id,
        "email": f"invite-{uuid4().hex[:6]}@acme.local",
        "role": UserRole.OPERATOR,
        "token_hash": hash_secret("invitation-token"),
        "expires_at": datetime.now(UTC) + timedelta(days=365),
        "invited_by_user_id": invited_by_user_id,
    }
    values.update(overrides)
    return StaffInvitation(**values)


def make_edge_device(organization_id: object, **overrides: object) -> EdgeDevice:
    values = {
        "organization_id": organization_id,
        "name": "Edge Device",
        "device_identifier": f"edge-{uuid4().hex[:10]}",
        "pairing_code_hash": hash_secret("pairing"),
        "pairing_status": PairingStatus.PAIRED,
        "credential_hash": hash_secret("credential"),
        "status": DeviceStatus.ONLINE,
    }
    values.update(overrides)
    return EdgeDevice(**values)


def make_camera(organization_id: object, edge_device_id: object, **overrides: object) -> Camera:
    values = {
        "organization_id": organization_id,
        "edge_device_id": edge_device_id,
        "name": f"camera-{uuid4().hex[:6]}",
        "location_name": "Main Hallway",
        "enabled": True,
        "status": CameraStatus.PENDING,
    }
    values.update(overrides)
    return Camera(**values)


def make_camera_health_report(
    organization_id: object,
    camera_id: object,
    edge_device_id: object,
    **overrides: object,
) -> CameraHealthReport:
    values = {
        "organization_id": organization_id,
        "camera_id": camera_id,
        "edge_device_id": edge_device_id,
        "status": CameraStatus.ONLINE,
        "received_at": datetime.now(UTC),
    }
    values.update(overrides)
    return CameraHealthReport(**values)


def make_zone(organization_id: object, camera_id: object, **overrides: object) -> Zone:
    values = {
        "organization_id": organization_id,
        "camera_id": camera_id,
        "name": f"zone-{uuid4().hex[:6]}",
        "zone_type": ZoneType.RESTRICTED,
        "normalized_polygon": [{"x": 0.1, "y": 0.1}, {"x": 0.2, "y": 0.1}, {"x": 0.2, "y": 0.2}],
        "intrusion_enabled": True,
        "crowd_enabled": False,
    }
    values.update(overrides)
    return Zone(**values)


def make_event(organization_id: object, camera_id: object, **overrides: object) -> Event:
    values = {
        "organization_id": organization_id,
        "camera_id": camera_id,
        "edge_event_id": f"evt-{uuid4().hex[:10]}",
        "event_type": EventType.PERSON,
        "severity": EventSeverity.MEDIUM,
        "confidence": 0.9,
        "status": EventStatus.ACTIVE,
        "occurred_at": datetime.now(UTC),
    }
    values.update(overrides)
    return Event(**values)


def make_alert_rule(
    organization_id: object, created_by_user_id: object, **overrides: object
) -> AlertRule:
    camera_id = overrides.pop("camera_id", None)
    zone_id = overrides.pop("zone_id", None)
    values = {
        "organization_id": organization_id,
        "name": f"rule-{uuid4().hex[:6]}",
        "event_type": EventType.INTRUSION,
        "minimum_confidence": 0.7,
        "cooldown_seconds": 60,
        "enabled": True,
        "channel_in_app": True,
        "channel_email": False,
        "created_by_user_id": created_by_user_id,
    }
    values.update(overrides)
    rule = AlertRule(**values)
    if camera_id is not None:
        rule.cameras.append(AlertRuleCamera(camera_id=camera_id))
    if zone_id is not None:
        rule.zones.append(AlertRuleZone(zone_id=zone_id))
    return rule


def make_metric_bucket(
    organization_id: object,
    edge_device_id: object,
    camera_id: object,
    **overrides: object,
) -> MetricBucket:
    values = {
        "organization_id": organization_id,
        "edge_device_id": edge_device_id,
        "camera_id": camera_id,
        "zone_id": None,
        "metric_type": overrides.pop("metric_type", "occupancy"),
        "bucket_start": datetime.now(UTC).replace(second=0, microsecond=0),
        "bucket_seconds": 60,
        "value": 5,
        "minimum_value": 4,
        "maximum_value": 6,
        "last_value": 5,
        "sample_count": 12,
        "edge_idempotency_key": f"metric-{uuid4().hex[:10]}",
        "payload_hash": "0" * 64,
        "received_at": datetime.now(UTC),
    }
    values.update(overrides)
    return MetricBucket(**values)
