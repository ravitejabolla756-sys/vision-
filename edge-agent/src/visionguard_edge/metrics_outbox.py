from __future__ import annotations

import json
import os
import sqlite3
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any


class MetricsOutboxError(RuntimeError):
    pass


@dataclass(slots=True)
class QueuedMetric:
    idempotency_key: str
    payload: dict[str, Any]
    status: str
    attempts: int
    last_error: str | None
    created_at: float
    updated_at: float


def default_metrics_outbox_path() -> Path:
    if os.name == "nt":
        base = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
        return base / "VisionGuard" / "edge-agent" / "metrics-outbox.sqlite3"
    base = Path(os.environ.get("XDG_STATE_HOME", Path.home() / ".local" / "state"))
    return base / "visionguard" / "edge-agent" / "metrics-outbox.sqlite3"


class MetricsOutbox:
    def __init__(self, path: Path | None = None) -> None:
        self.path = path or default_metrics_outbox_path()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def enqueue(self, *, idempotency_key: str, payload: dict[str, Any]) -> bool:
        now = time.time()
        try:
            with self._connect() as connection:
                cursor = connection.execute(
                    """
                    INSERT OR IGNORE INTO edge_metrics (
                        idempotency_key, payload_json, status, attempts, created_at, updated_at
                    )
                    VALUES (?, ?, 'pending', 0, ?, ?)
                    """,
                    (
                        idempotency_key,
                        json.dumps(payload, separators=(",", ":"), sort_keys=True),
                        now,
                        now,
                    ),
                )
                return cursor.rowcount > 0
        except sqlite3.Error as exc:
            raise MetricsOutboxError("The local metrics queue could not be updated.") from exc

    def pending(self, *, limit: int = 100) -> list[QueuedMetric]:
        try:
            with self._connect() as connection:
                rows = connection.execute(
                    """
                    SELECT idempotency_key, payload_json, status, attempts, last_error,
                           created_at, updated_at
                    FROM edge_metrics
                    WHERE status IN ('pending', 'failed')
                    ORDER BY created_at ASC
                    LIMIT ?
                    """,
                    (limit,),
                ).fetchall()
        except sqlite3.Error as exc:
            raise MetricsOutboxError("The local metrics queue could not be read.") from exc
        return [self._row_to_metric(row) for row in rows]

    def list_all(self) -> list[QueuedMetric]:
        try:
            with self._connect() as connection:
                rows = connection.execute(
                    """
                    SELECT idempotency_key, payload_json, status, attempts, last_error,
                           created_at, updated_at
                    FROM edge_metrics
                    ORDER BY created_at ASC
                    """
                ).fetchall()
        except sqlite3.Error as exc:
            raise MetricsOutboxError("The local metrics queue could not be read.") from exc
        return [self._row_to_metric(row) for row in rows]

    def mark_sent(self, idempotency_key: str) -> None:
        self._update_status(idempotency_key=idempotency_key, status="sent", error=None)

    def mark_failed(self, idempotency_key: str, error: str) -> None:
        safe_error = error[:255]
        try:
            with self._connect() as connection:
                connection.execute(
                    """
                    UPDATE edge_metrics
                    SET status = 'failed',
                        attempts = attempts + 1,
                        last_error = ?,
                        updated_at = ?
                    WHERE idempotency_key = ?
                    """,
                    (safe_error, time.time(), idempotency_key),
                )
        except sqlite3.Error as exc:
            raise MetricsOutboxError("The local metrics queue could not be updated.") from exc

    def count_pending(self) -> int:
        try:
            with self._connect() as connection:
                row = connection.execute(
                    "SELECT COUNT(*) FROM edge_metrics WHERE status IN ('pending', 'failed')"
                ).fetchone()
        except sqlite3.Error as exc:
            raise MetricsOutboxError("The local metrics queue could not be read.") from exc
        return int(row[0])

    def _initialize(self) -> None:
        try:
            with self._connect() as connection:
                connection.execute(
                    """
                    CREATE TABLE IF NOT EXISTS edge_metrics (
                        idempotency_key TEXT PRIMARY KEY,
                        payload_json TEXT NOT NULL,
                        status TEXT NOT NULL,
                        attempts INTEGER NOT NULL DEFAULT 0,
                        last_error TEXT,
                        created_at REAL NOT NULL,
                        updated_at REAL NOT NULL
                    )
                    """
                )
        except sqlite3.Error as exc:
            raise MetricsOutboxError("The local metrics queue could not be initialized.") from exc

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.path)
        connection.execute("PRAGMA journal_mode=WAL")
        connection.row_factory = sqlite3.Row
        return connection

    def _update_status(self, *, idempotency_key: str, status: str, error: str | None) -> None:
        try:
            with self._connect() as connection:
                connection.execute(
                    """
                    UPDATE edge_metrics
                    SET status = ?, last_error = ?, updated_at = ?
                    WHERE idempotency_key = ?
                    """,
                    (status, error, time.time(), idempotency_key),
                )
        except sqlite3.Error as exc:
            raise MetricsOutboxError("The local metrics queue could not be updated.") from exc

    @staticmethod
    def _row_to_metric(row: sqlite3.Row) -> QueuedMetric:
        payload = json.loads(str(row["payload_json"]))
        if not isinstance(payload, dict):
            raise MetricsOutboxError("The local metrics queue contains an invalid payload.")
        return QueuedMetric(
            idempotency_key=str(row["idempotency_key"]),
            payload=payload,
            status=str(row["status"]),
            attempts=int(row["attempts"]),
            last_error=row["last_error"],
            created_at=float(row["created_at"]),
            updated_at=float(row["updated_at"]),
        )
