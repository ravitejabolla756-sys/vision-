from __future__ import annotations

from typing import Annotated

from fastapi import Depends
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.db.session import get_db_session
from app.main_state import get_realtime_broker
from app.services.metrics import MetricService


def get_metric_service(
    session: Annotated[Session, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> MetricService:
    return MetricService(
        session=session,
        settings=settings,
        realtime_publisher=get_realtime_broker(),
    )
