from __future__ import annotations

from datetime import UTC, datetime

from pydantic import BaseModel, ConfigDict


class StrictRequestModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class ResponseMeta(BaseModel):
    request_id: str


class PaginationMeta(BaseModel):
    limit: int
    next_cursor: str | None
    has_more: bool


class SuccessEnvelope[T](BaseModel):
    data: T
    meta: ResponseMeta


class PaginatedEnvelope[T](BaseModel):
    data: list[T]
    pagination: PaginationMeta
    meta: ResponseMeta


def utc_isoformat(value: datetime | None) -> str | None:
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=UTC)
    return value.astimezone(UTC).isoformat().replace("+00:00", "Z")
