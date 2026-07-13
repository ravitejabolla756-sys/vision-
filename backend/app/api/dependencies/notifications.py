from __future__ import annotations

from typing import Annotated

from fastapi import Depends
from redis import Redis
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.db.session import get_db_session
from app.main_state import get_realtime_broker
from app.services.notifications import NotificationService


def get_redis_client(settings: Annotated[Settings, Depends(get_settings)]) -> Redis:
    return Redis.from_url(settings.redis_url, encoding="utf-8", decode_responses=True)


def get_notification_service(
    session: Annotated[Session, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> NotificationService:
    return NotificationService(
        session=session,
        settings=settings,
        realtime_publisher=get_realtime_broker(),
    )
