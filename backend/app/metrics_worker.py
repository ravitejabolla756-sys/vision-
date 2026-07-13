from __future__ import annotations

import argparse
import socket
import time

from sqlalchemy.exc import SQLAlchemyError

from app.core.config import get_settings
from app.core.logging import configure_logging
from app.db.session import get_session_factory
from app.services.metrics import MetricService


def main() -> None:
    parser = argparse.ArgumentParser(prog="visionguard-metrics-worker")
    parser.add_argument("--once", action="store_true", help="Run one maintenance pass and exit")
    args = parser.parse_args()

    settings = get_settings()
    configure_logging(settings.log_level)
    worker_id = f"metrics-{socket.gethostname()}"

    while True:
        session = get_session_factory()()
        try:
            result = MetricService(session=session, settings=settings).run_maintenance_once(
                worker_id=worker_id
            )
            print(result.model_dump_json())
        except SQLAlchemyError:
            session.rollback()
            if args.once:
                raise
            print('{"status":"retry","reason":"database_unavailable"}')
        finally:
            session.close()
        if args.once:
            return
        time.sleep(settings.metrics_worker_poll_seconds)


if __name__ == "__main__":
    main()
