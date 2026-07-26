from __future__ import annotations

import html
import json
import logging
import urllib.error
import urllib.request
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Protocol

from app.core.config import Settings
from app.db.enums import EventType
from app.db.models import Notification

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class EmailMessage:
    to_email: str
    subject: str
    text_body: str
    html_body: str
    idempotency_key: str


@dataclass(frozen=True, slots=True)
class EmailSendResult:
    provider_name: str
    provider_message_id: str | None
    status: str


class TransientEmailProviderError(RuntimeError):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


class PermanentEmailProviderError(RuntimeError):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


class EmailProvider(Protocol):
    name: str

    def send(self, message: EmailMessage) -> EmailSendResult: ...


class ConsoleEmailProvider:
    name = "console"

    def send(self, message: EmailMessage) -> EmailSendResult:
        logger.info(
            "email_console_delivery",
            extra={"provider": self.name, "recipient": mask_email(message.to_email)},
        )
        return EmailSendResult(
            provider_name=self.name,
            provider_message_id=f"console-{uuid.uuid4()}",
            status="delivered",
        )


class ResendEmailProvider:
    name = "resend"

    def __init__(
        self, *, api_key: str, from_address: str, from_name: str, timeout_seconds: int = 10
    ):
        self.api_key = api_key
        self.from_address = from_address
        self.from_name = from_name
        self.timeout_seconds = timeout_seconds

    def send(self, message: EmailMessage) -> EmailSendResult:
        payload = {
            "from": f"{self.from_name} <{self.from_address}>",
            "to": [message.to_email],
            "subject": message.subject,
            "text": message.text_body,
            "html": message.html_body,
        }
        request = urllib.request.Request(
            "https://api.resend.com/emails",
            data=json.dumps(payload).encode("utf-8"),
            method="POST",
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
                "Idempotency-Key": message.idempotency_key,
            },
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout_seconds) as response:
                body = json.loads(response.read().decode("utf-8"))
                return EmailSendResult(
                    provider_name=self.name,
                    provider_message_id=str(body.get("id")) if body.get("id") else None,
                    status="sent",
                )
        except urllib.error.HTTPError as exc:
            if exc.code == 429 or 500 <= exc.code <= 599:
                raise TransientEmailProviderError(f"resend_http_{exc.code}") from exc
            raise PermanentEmailProviderError(f"resend_http_{exc.code}") from exc
        except (TimeoutError, urllib.error.URLError) as exc:
            raise TransientEmailProviderError("resend_network_error") from exc


def get_email_provider(settings: Settings) -> EmailProvider:
    if settings.email_provider == "console":
        return ConsoleEmailProvider()
    if not settings.resend_api_key:
        raise PermanentEmailProviderError("resend_api_key_missing")
    if not settings.email_from_address:
        raise PermanentEmailProviderError("email_from_address_missing")
    return ResendEmailProvider(
        api_key=settings.resend_api_key,
        from_address=settings.email_from_address,
        from_name=settings.email_from_name,
    )


def build_event_email(
    *,
    settings: Settings,
    notification: Notification,
    recipient_email: str,
) -> EmailMessage:
    event = notification.event
    camera_name = event.camera.name if event.camera is not None else "Unknown camera"
    zone_name = event.zone.name if event.zone is not None else None
    occurred_at = _utc_iso(event.occurred_at)
    event_url = f"{settings.public_app_url.rstrip('/')}/events/{event.id}"
    safe_camera = html.escape(camera_name)
    safe_zone = html.escape(zone_name or "Not specified")
    safe_type = html.escape(event.event_type.value.replace("_", " "))
    safe_severity = html.escape(notification.severity.value)
    safe_url = html.escape(event_url, quote=True)
    if event.event_type == EventType.FIRE:
        msg_text = f"Fire detected at {camera_name}"
        subject = f"Critical alert: Fire detected at {camera_name}"
    elif event.event_type == EventType.FIGHT:
        msg_text = f"Possible fight detected at {camera_name}"
        subject = f"Security alert: Possible fight detected at {camera_name}"
    elif event.event_type == EventType.FALL:
        msg_text = f"Safety alert: Possible fall detected at {camera_name}"
        subject = f"Safety alert: Possible fall detected at {camera_name}"
    elif event.event_type == EventType.INTRUSION:
        msg_text = f"Restricted-zone intrusion at {camera_name}"
        subject = f"Security alert: Restricted-zone intrusion at {camera_name}"
    elif event.event_type == EventType.CROWD:
        msg_text = f"Crowd threshold exceeded at {camera_name}"
        subject = f"VisionGuard alert: Crowd threshold exceeded at {camera_name}"
    else:
        msg_text = "VisionGuard detected an event that requires staff review."
        subject = f"VisionGuard event requires review: {event.event_type.value}"

    safe_msg = html.escape(msg_text)

    text_body = (
        "VISION OS\n\n"
        f"{msg_text}\n\n"
        f"Event type: {event.event_type.value}\n"
        f"Severity: {notification.severity.value}\n"
        f"Camera: {camera_name}\n"
        f"Location: {zone_name or 'Not specified'}\n"
        f"Detected at: {occurred_at}\n"
        f"Review link: {event_url}\n\n"
        "This message does not include identifiable person images, "
        "camera credentials, or media links."
    )
    html_body = (
        "<!doctype html><html><body>"
        "<h1>VISION OS</h1>"
        f"<p>{safe_msg}</p>"
        "<ul>"
        f"<li><strong>Event type:</strong> {safe_type}</li>"
        f"<li><strong>Severity:</strong> {safe_severity}</li>"
        f"<li><strong>Camera:</strong> {safe_camera}</li>"
        f"<li><strong>Location:</strong> {safe_zone}</li>"
        f"<li><strong>Detected at:</strong> {html.escape(occurred_at)}</li>"
        "</ul>"
        f'<p><a href="{safe_url}">Open event in dashboard</a></p>'
        "<p>No identifiable person images, camera credentials, or media links are included.</p>"
        "</body></html>"
    )
    return EmailMessage(
        to_email=recipient_email,
        subject=subject,
        text_body=text_body,
        html_body=html_body,
        idempotency_key=f"email:{notification.id}",
    )


def mask_email(value: str) -> str:
    local, _, domain = value.partition("@")
    if not domain:
        return "***"
    prefix = local[:1] if local else "*"
    return f"{prefix}***@{domain}"


def _utc_iso(value: datetime) -> str:
    if value.tzinfo is None:
        value = value.replace(tzinfo=UTC)
    return value.astimezone(UTC).isoformat().replace("+00:00", "Z")
