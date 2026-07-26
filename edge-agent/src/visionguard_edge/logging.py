from __future__ import annotations

import json
import logging
import re
import threading
import time
from datetime import UTC, datetime

_RTSP_PATTERN = re.compile(r"rtsps?://[^\s\"']+", re.IGNORECASE)
_SECRET_PATTERN = re.compile(
    r"(?i)\b(authorization|bearer|password|token|credential|api[_-]?key)\b"
    r"\s*[:=]\s*[^\s,;]+"
)


def redact_log_message(message: str, *, max_length: int = 2048) -> str:
    redacted = _RTSP_PATTERN.sub("<redacted-rtsp-url>", message)
    redacted = _SECRET_PATTERN.sub(lambda match: f"{match.group(1)}=<redacted>", redacted)
    if len(redacted) > max_length:
        return f"{redacted[:max_length]}<truncated>"
    return redacted


class BoundedRepeatFilter(logging.Filter):
    """Suppresses identical log bursts without retaining unbounded message history."""

    def __init__(self, *, window_seconds: float = 10.0, max_repeats: int = 20) -> None:
        super().__init__()
        self.window_seconds = window_seconds
        self.max_repeats = max_repeats
        self._lock = threading.Lock()
        self._message: str | None = None
        self._window_started = 0.0
        self._count = 0

    def filter(self, record: logging.LogRecord) -> bool:
        message = redact_log_message(record.getMessage())
        now = time.monotonic()
        with self._lock:
            if message != self._message or now - self._window_started >= self.window_seconds:
                self._message = message
                self._window_started = now
                self._count = 1
                return True
            self._count += 1
            return self._count <= self.max_repeats


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "timestamp": datetime.now(UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": redact_log_message(record.getMessage()),
        }
        return json.dumps(payload)


def configure_logging(level: str) -> None:
    handler = logging.StreamHandler()
    handler.addFilter(BoundedRepeatFilter())
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger()
    root.handlers.clear()
    root.addHandler(handler)
    root.setLevel(level.upper())
