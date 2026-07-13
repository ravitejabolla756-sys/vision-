from __future__ import annotations

from typing import Annotated

from fastapi import Depends
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.db.session import get_db_session
from app.main_state import get_realtime_broker
from app.services.events import EventService
from app.services.storage import ObjectStorage, S3ObjectStorage


def get_object_storage(
    settings: Annotated[Settings, Depends(get_settings)],
) -> ObjectStorage:
    return S3ObjectStorage(settings=settings)


def get_event_service(
    session: Annotated[Session, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
    storage: Annotated[ObjectStorage, Depends(get_object_storage)],
) -> EventService:
    return EventService(
        session=session,
        settings=settings,
        storage=storage,
        realtime_publisher=get_realtime_broker(),
    )
