from __future__ import annotations

import base64
import binascii
import json
import uuid
from datetime import UTC, datetime

from fastapi import status
from pydantic import BaseModel, ValidationError

from app.api.errors import ApiError


class CursorPayload(BaseModel):
    created_at: datetime
    id: uuid.UUID


def ensure_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def encode_cursor(*, created_at: datetime, item_id: uuid.UUID) -> str:
    payload = {
        "created_at": ensure_utc(created_at).isoformat().replace("+00:00", "Z"),
        "id": str(item_id),
    }
    encoded = base64.urlsafe_b64encode(
        json.dumps(payload, separators=(",", ":")).encode("utf-8")
    ).decode("ascii")
    return encoded.rstrip("=")


def decode_cursor(value: str) -> CursorPayload:
    try:
        padded = value + "=" * (-len(value) % 4)
        decoded = base64.b64decode(padded, altchars=b"-_", validate=True).decode("utf-8")
        payload = CursorPayload.model_validate_json(decoded)
    except (binascii.Error, UnicodeDecodeError, ValidationError, ValueError) as exc:
        raise ApiError(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            code="INVALID_CURSOR",
            message="The pagination cursor is invalid.",
        ) from exc
    payload.created_at = ensure_utc(payload.created_at)
    return payload
