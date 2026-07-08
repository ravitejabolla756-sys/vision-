from __future__ import annotations

from typing import Any

from app.core.request_context import get_request_id


def success_response(data: Any) -> dict[str, Any]:
    return {"data": data, "meta": {"request_id": get_request_id()}}
