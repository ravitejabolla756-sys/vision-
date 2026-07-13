from __future__ import annotations

import logging
import signal
import time
import uuid

from redis import Redis

from app.core.config import get_settings
from app.core.logging import configure_logging
from app.db.session import get_session_factory
from app.services.notifications import NotificationService
from app.services.realtime import RedisRealtimePublisher

logger = logging.getLogger(__name__)


def main() -> None:
    settings = get_settings()
    configure_logging(settings.log_level)
    worker_id = f"notification-worker-{uuid.uuid4()}"
    should_stop = False

    def stop(_: int, __: object) -> None:
        nonlocal should_stop
        should_stop = True

    signal.signal(signal.SIGINT, stop)
    signal.signal(signal.SIGTERM, stop)
    redis_client = Redis.from_url(settings.redis_url, encoding="utf-8", decode_responses=True)
    realtime_publisher = RedisRealtimePublisher(settings=settings)
    logger.info("notification_worker_started", extra={"worker_id": worker_id})
    while not should_stop:
        processed = run_once(
            worker_id=worker_id,
            redis_client=redis_client,
            realtime_publisher=realtime_publisher,
        )
        if processed == 0:
            time.sleep(settings.notification_worker_poll_seconds)
    redis_client.close()
    realtime_publisher.close()
    logger.info("notification_worker_stopped", extra={"worker_id": worker_id})


def run_once(
    *,
    worker_id: str,
    redis_client: Redis | None = None,
    realtime_publisher: RedisRealtimePublisher | None = None,
) -> int:
    settings = get_settings()
    session_factory = get_session_factory()
    session = session_factory()
    try:
        service = NotificationService(
            session=session,
            settings=settings,
            redis_client=redis_client,
            realtime_publisher=realtime_publisher,
            worker_id=worker_id,
        )
        evaluations = service.process_due_evaluations()
        deliveries = service.process_due_deliveries()
        return evaluations + deliveries
    finally:
        session.close()


if __name__ == "__main__":
    main()
