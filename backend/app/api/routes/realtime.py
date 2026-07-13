from __future__ import annotations

import asyncio
import uuid
from collections.abc import Callable
from typing import Any

from fastapi import APIRouter, WebSocket
from sqlalchemy.orm import Session
from starlette.websockets import WebSocketDisconnect

from app.api.schemas.realtime import RealtimeMessage
from app.core.config import Settings, get_settings
from app.db.session import get_session_factory
from app.main_state import get_realtime_broker, get_realtime_manager
from app.services.auth import AuthService
from app.services.realtime import (
    WS_CLOSE_POLICY_VIOLATION,
    WS_CLOSE_TRY_AGAIN_LATER,
    RealtimeConnection,
    realtime_message,
)

API_V1_PREFIX = get_settings().api_v1_prefix
router = APIRouter(prefix=f"{API_V1_PREFIX}/ws", tags=["realtime"])


@router.websocket("/events")
async def events_websocket(websocket: WebSocket) -> None:
    settings = get_settings()
    if not _origin_allowed(websocket, settings):
        await websocket.close(code=WS_CLOSE_POLICY_VIOLATION)
        return
    if websocket.url.query:
        await websocket.close(code=WS_CLOSE_POLICY_VIOLATION)
        return

    user = _authenticate_websocket(websocket, settings)
    if user is None:
        await websocket.close(code=WS_CLOSE_POLICY_VIOLATION)
        return

    broker = get_realtime_broker()
    manager = get_realtime_manager()
    if broker is None or manager is None or not broker.is_available():
        await websocket.close(code=WS_CLOSE_TRY_AGAIN_LATER)
        return

    try:
        connection = await manager.add(
            websocket=websocket,
            organization_id=user.organization_id,
            user_id=user.id,
        )
    except Exception:
        await websocket.close(code=WS_CLOSE_POLICY_VIOLATION)
        return

    await websocket.accept()
    await websocket.send_json(
        _connection_ready_message(
            settings=settings,
            user_id=user.id,
            organization_id=user.organization_id,
        ).model_dump(mode="json")
    )

    tasks = [
        asyncio.create_task(_send_loop(connection), name="realtime-ws-send"),
        asyncio.create_task(_receive_loop(websocket), name="realtime-ws-receive"),
        asyncio.create_task(_heartbeat_loop(connection, settings), name="realtime-ws-heartbeat"),
        asyncio.create_task(
            _auth_revalidation_loop(
                connection=connection,
                settings=settings,
                authenticate=lambda: _authenticate_websocket(websocket, settings),
            ),
            name="realtime-ws-auth-revalidation",
        ),
    ]
    try:
        done, pending = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        for task in pending:
            task.cancel()
        for task in done:
            task.result()
    except WebSocketDisconnect:
        pass
    except asyncio.CancelledError:
        raise
    except Exception:
        await websocket.close(code=WS_CLOSE_TRY_AGAIN_LATER)
    finally:
        for task in tasks:
            if not task.done():
                task.cancel()
        await manager.remove(connection)


def _origin_allowed(websocket: WebSocket, settings: Settings) -> bool:
    origin = websocket.headers.get("origin")
    if origin is None:
        return False
    allowed = set(settings.websocket_origins)
    if "*" in allowed:
        return settings.environment in {"development", "test"}
    return origin in allowed


def _authenticate_websocket(websocket: WebSocket, settings: Settings) -> Any | None:
    access_token = websocket.cookies.get(settings.access_cookie_name)
    if access_token is None:
        return None
    session: Session = get_session_factory()()
    try:
        return (
            AuthService(session=session, settings=settings)
            .get_authenticated_user(access_token)
            .user
        )
    except Exception:
        return None
    finally:
        session.close()


def _connection_ready_message(
    *,
    settings: Settings,
    user_id: uuid.UUID,
    organization_id: uuid.UUID,
) -> RealtimeMessage:
    return realtime_message(
        "connection.ready",
        {
            "user_id": str(user_id),
            "organization_id": str(organization_id),
            "protocol_version": 1,
            "resync_required": True,
            "resync_endpoint": f"{settings.api_v1_prefix}/events",
        },
    )


async def _send_loop(connection: RealtimeConnection) -> None:
    while True:
        message = await connection.queue.get()
        await connection.websocket.send_json(message.model_dump(mode="json"))


async def _receive_loop(websocket: WebSocket) -> None:
    while True:
        payload = await websocket.receive_json()
        if isinstance(payload, dict) and payload.get("type") == "client.pong":
            continue


async def _heartbeat_loop(connection: RealtimeConnection, settings: Settings) -> None:
    while True:
        await asyncio.sleep(settings.realtime_heartbeat_interval_seconds)
        await connection.queue.put(
            realtime_message(
                "system.heartbeat",
                {"resync_required": False},
            )
        )


async def _auth_revalidation_loop(
    *,
    connection: RealtimeConnection,
    settings: Settings,
    authenticate: Callable[[], Any | None],
) -> None:
    while True:
        await asyncio.sleep(settings.realtime_auth_revalidation_interval_seconds)
        user = authenticate()
        if user is None or user.id != connection.user_id:
            await connection.websocket.close(code=WS_CLOSE_POLICY_VIOLATION)
            return
