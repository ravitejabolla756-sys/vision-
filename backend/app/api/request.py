from __future__ import annotations

from fastapi import Request


def client_ip(request: Request) -> str | None:
    client = request.client
    return client.host if client is not None else None


def user_agent(request: Request) -> str | None:
    value = request.headers.get("user-agent")
    return value[:512] if value else None
