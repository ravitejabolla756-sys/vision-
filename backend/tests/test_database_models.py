from __future__ import annotations

import uuid

import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.enums import (
    EventType,
    NotificationChannel,
    NotificationDeliveryStatus,
    NotificationReadStatus,
)
from app.db.models import (
    AlertRuleRecipient,
    Camera,
    EdgeDevice,
    Notification,
    NotificationDelivery,
    Organization,
    User,
    Zone,
)
from tests.factories import (
    make_alert_rule,
    make_camera,
    make_edge_device,
    make_event,
    make_organization,
    make_refresh_token,
    make_staff_invitation,
    make_user,
    make_zone,
)


def build_graph(db_session: Session) -> tuple[Organization, User, EdgeDevice, Camera, Zone]:
    organization = make_organization(slug="school-a")
    db_session.add(organization)
    db_session.flush()
    user = make_user(organization.id, email="owner@school-a.local")
    db_session.add(user)
    db_session.flush()
    edge_device = make_edge_device(organization.id, device_identifier="edge-school-a")
    db_session.add(edge_device)
    db_session.flush()
    camera = make_camera(organization.id, edge_device.id, name="Gate A")
    db_session.add(camera)
    db_session.flush()
    zone = make_zone(organization.id, camera.id, name="Restricted Zone")
    db_session.add(zone)
    db_session.flush()
    return organization, user, edge_device, camera, zone


def test_model_creation_and_relationships(db_session: Session) -> None:
    organization, user, _edge_device, camera, zone = build_graph(db_session)
    event = make_event(organization.id, camera.id, zone_id=zone.id, event_type=EventType.INTRUSION)
    db_session.add(event)
    db_session.commit()

    assert user.organization.slug == "school-a"
    assert camera.organization_id == organization.id
    assert event.zone_id == zone.id


def test_duplicate_organization_slug_rejected(db_session: Session) -> None:
    db_session.add(make_organization(slug="same-slug"))
    db_session.commit()
    db_session.add(make_organization(slug="same-slug"))

    with pytest.raises(IntegrityError):
        db_session.commit()


def test_duplicate_user_email_within_organization_rejected(db_session: Session) -> None:
    organization = make_organization(slug="org-email")
    db_session.add(organization)
    db_session.flush()
    db_session.add(make_user(organization.id, email="shared@school.local"))
    db_session.commit()
    db_session.add(make_user(organization.id, email="shared@school.local"))

    with pytest.raises(IntegrityError):
        db_session.commit()


def test_same_email_allowed_across_organizations(db_session: Session) -> None:
    org_a = make_organization(slug="org-a")
    org_b = make_organization(slug="org-b")
    db_session.add_all([org_a, org_b])
    db_session.flush()
    db_session.add_all(
        [
            make_user(org_a.id, email="shared@school.local"),
            make_user(org_b.id, email="shared@school.local"),
        ]
    )
    db_session.commit()


def test_duplicate_pending_invitation_within_organization_rejected(
    db_session: Session,
) -> None:
    organization = make_organization(slug="invitation-org")
    db_session.add(organization)
    db_session.flush()
    inviter = make_user(organization.id)
    db_session.add(inviter)
    db_session.flush()
    db_session.add(
        make_staff_invitation(
            organization.id,
            inviter.id,
            email="pending@school.local",
        )
    )
    db_session.commit()
    db_session.add(
        make_staff_invitation(
            organization.id,
            inviter.id,
            email="pending@school.local",
        )
    )

    with pytest.raises(IntegrityError):
        db_session.commit()


def test_duplicate_edge_event_rejected(db_session: Session) -> None:
    organization, _user, _edge_device, camera, _zone = build_graph(db_session)
    event_a = make_event(organization.id, camera.id, edge_event_id="dup-edge-event")
    event_b = make_event(organization.id, camera.id, edge_event_id="dup-edge-event")
    db_session.add_all([event_a, event_b])

    with pytest.raises(IntegrityError):
        db_session.commit()


def test_confidence_range_constraint(db_session: Session) -> None:
    organization, _user, _edge_device, camera, _zone = build_graph(db_session)
    db_session.add(make_event(organization.id, camera.id, confidence=1.4))

    with pytest.raises(IntegrityError):
        db_session.commit()


def test_zone_polygon_validation() -> None:
    with pytest.raises(ValueError):
        make_zone(
            uuid.uuid4(),
            uuid.uuid4(),
            normalized_polygon=[{"x": 1.1, "y": 0.2}, {"x": 0.2, "y": 0.2}, {"x": 0.3, "y": 0.3}],
        )


def test_cascade_delete_refresh_tokens(db_session: Session) -> None:
    organization = make_organization(slug="cascade-org")
    db_session.add(organization)
    db_session.flush()
    user = make_user(organization.id)
    db_session.add(user)
    db_session.flush()
    token = make_refresh_token(user.id)
    db_session.add(token)
    db_session.commit()

    db_session.delete(user)
    db_session.commit()

    assert db_session.get(type(token), token.id) is None


def test_alert_rule_recipient_and_notification_relationships(db_session: Session) -> None:
    organization, user, _edge_device, camera, zone = build_graph(db_session)
    rule = make_alert_rule(organization.id, user.id, camera_id=camera.id, zone_id=zone.id)
    db_session.add(rule)
    db_session.flush()
    recipient = AlertRuleRecipient(alert_rule_id=rule.id, user_id=user.id)
    event = make_event(organization.id, camera.id, zone_id=zone.id, event_type=EventType.INTRUSION)
    db_session.add_all([recipient, event])
    db_session.flush()
    notification = Notification(
        organization_id=organization.id,
        event_id=event.id,
        alert_rule_id=rule.id,
        recipient_user_id=user.id,
        title="VisionGuard intrusion event",
        body="VisionGuard detected an event that requires staff review.",
        severity=event.severity,
        status=NotificationReadStatus.UNREAD,
        idempotency_key="notif-1",
    )
    db_session.add(notification)
    db_session.flush()
    delivery = NotificationDelivery(
        organization_id=organization.id,
        notification_id=notification.id,
        channel=NotificationChannel.IN_APP,
        status=NotificationDeliveryStatus.DELIVERED,
        next_attempt_at=event.created_at,
        idempotency_key="delivery-1",
    )
    db_session.add(delivery)
    db_session.commit()

    assert rule.recipients[0].user_id == user.id
    assert event.notifications[0].idempotency_key == "notif-1"
    assert event.notifications[0].deliveries[0].idempotency_key == "delivery-1"
