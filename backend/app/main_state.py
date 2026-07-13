from __future__ import annotations

from app.services.realtime import RealtimeBroker, RealtimeConnectionManager

_realtime_broker: RealtimeBroker | None = None
_realtime_manager: RealtimeConnectionManager | None = None


def set_realtime_components(
    *,
    broker: RealtimeBroker | None,
    manager: RealtimeConnectionManager | None,
) -> None:
    global _realtime_broker
    global _realtime_manager
    _realtime_broker = broker
    _realtime_manager = manager


def get_realtime_broker() -> RealtimeBroker | None:
    return _realtime_broker


def get_realtime_manager() -> RealtimeConnectionManager | None:
    return _realtime_manager
