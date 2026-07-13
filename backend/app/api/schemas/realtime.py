from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import Field

from app.api.schemas.common import StrictRequestModel

RealtimeMessageType = Literal[
    "connection.ready",
    "system.heartbeat",
    "event.created",
    "event.updated",
    "event.media_updated",
    "notification.created",
    "notification.updated",
    "metric.updated",
]


class RealtimeMessage(StrictRequestModel):
    version: Literal[1] = 1
    message_id: uuid.UUID = Field(default_factory=uuid.uuid4)
    type: RealtimeMessageType
    occurred_at: datetime
    payload: dict[str, Any]
