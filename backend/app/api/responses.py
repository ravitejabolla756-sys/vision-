from __future__ import annotations

from typing import Any

from app.core.request_context import get_request_id


def success_response(data: Any) -> dict[str, Any]:
    return {"data": data, "meta": {"request_id": get_request_id()}}


def paginated_response(
    data: Any,
    *,
    limit: int,
    next_cursor: str | None,
    has_more: bool,
) -> dict[str, Any]:
    return {
        "data": data,
        "pagination": {
            "limit": limit,
            "next_cursor": next_cursor,
            "has_more": has_more,
        },
        "meta": {"request_id": get_request_id()},
    }
