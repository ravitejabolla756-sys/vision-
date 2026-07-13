from __future__ import annotations

import logging
import random
import socket
import sys
import time
from collections.abc import Callable

from visionguard_edge import __version__
from visionguard_edge.client import (
    EdgeApiClient,
    EdgeAuthenticationError,
    EdgeTemporaryError,
    HeartbeatResult,
)
from visionguard_edge.identity import DeviceIdentity, IdentityStore

LOGGER = logging.getLogger(__name__)


class HeartbeatRunner:
    def __init__(
        self,
        *,
        client: EdgeApiClient,
        store: IdentityStore,
        max_attempts: int,
        base_delay_seconds: float,
        max_delay_seconds: float,
        sleeper: Callable[[float], None] = time.sleep,
        jitter: Callable[[], float] = random.random,
    ) -> None:
        self.client = client
        self.store = store
        self.max_attempts = max_attempts
        self.base_delay_seconds = base_delay_seconds
        self.max_delay_seconds = max_delay_seconds
        self.sleeper = sleeper
        self.jitter = jitter
        self.started_at = time.monotonic()

    def heartbeat_once(self, identity: DeviceIdentity) -> HeartbeatResult:
        for attempt in range(self.max_attempts):
            try:
                result = self.client.heartbeat(
                    identity,
                    agent_version=__version__,
                    platform=sys.platform,
                    hostname=socket.gethostname(),
                    uptime_seconds=max(0, int(time.monotonic() - self.started_at)),
                )
                if result.next_heartbeat_interval_seconds != identity.heartbeat_interval_seconds:
                    identity.heartbeat_interval_seconds = result.next_heartbeat_interval_seconds
                    self.store.save(identity, force=True)
                return result
            except EdgeAuthenticationError:
                LOGGER.error("Edge authentication failed; re-pairing is required")
                raise
            except EdgeTemporaryError:
                if attempt + 1 >= self.max_attempts:
                    raise
                delay = min(
                    self.max_delay_seconds,
                    self.base_delay_seconds * (2**attempt),
                )
                delay += min(delay * 0.25, self.max_delay_seconds - delay) * self.jitter()
                LOGGER.warning(
                    "Heartbeat failed temporarily; retrying",
                    extra={"attempt": attempt + 1},
                )
                self.sleeper(delay)
        raise RuntimeError("unreachable")

    def run(self, identity: DeviceIdentity) -> None:
        while True:
            self.heartbeat_once(identity)
            self.sleeper(identity.heartbeat_interval_seconds)
