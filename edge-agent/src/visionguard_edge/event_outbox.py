from __future__ import annotations

import json
import os
import sqlite3
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any


class EventOutboxError(RuntimeError):
    pass


@dataclass(slots=True)
class QueuedEvent:
    edge_event_id: str
    payload: dict[str, Any]
    snapshot_path: str | None
    clip_path: str | None
    status: str
    attempts: int
    last_error: str | None
    created_at: float
    updated_at: float


def default_outbox_path() -> Path:
    if os.name == "nt":
        base = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
        return base / "VisionGuard" / "edge-agent" / "outbox.sqlite3"
    base = Path(os.environ.get("XDG_STATE_HOME", Path.home() / ".local" / "state"))
    return base / "visionguard" / "edge-agent" / "outbox.sqlite3"


class EventOutbox:
    def __init__(self, path: Path | None = None) -> None:
        self.path = path or default_outbox_path()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def enqueue(
        self,
        *,
        edge_event_id: str,
        payload: dict[str, Any],
        snapshot_path: str | None = None,
        clip_path: str | None = None,
    ) -> bool:
        now = time.time()
        try:
            with self._connect() as connection:
                cursor = connection.execute(
                    """
                    INSERT OR IGNORE INTO edge_events (
                        edge_event_id, payload_json, snapshot_path, clip_path,
                        status, attempts, created_at, updated_at
                    )
                    VALUES (?, ?, ?, ?, 'pending', 0, ?, ?)
                    """,
                    (
                        edge_event_id,
                        json.dumps(payload, separators=(",", ":"), sort_keys=True),
                        snapshot_path,
                        clip_path,
                        now,
                        now,
                    ),
                )
                return cursor.rowcount > 0
        except sqlite3.Error as exc:
            raise EventOutboxError("The local event queue could not be updated.") from exc

    def pending(self) -> list[QueuedEvent]:
        try:
            with self._connect() as connection:
                rows = connection.execute(
                    """
                    SELECT edge_event_id, payload_json, snapshot_path, clip_path,
                           status, attempts, last_error, created_at, updated_at
                    FROM edge_events
                    WHERE status IN ('pending', 'failed')
                    ORDER BY created_at ASC
                    """
                ).fetchall()
        except sqlite3.Error as exc:
            raise EventOutboxError("The local event queue could not be read.") from exc
        return [self._row_to_event(row) for row in rows]

    def list_all(self) -> list[QueuedEvent]:
        try:
            with self._connect() as connection:
                rows = connection.execute(
                    """
                    SELECT edge_event_id, payload_json, snapshot_path, clip_path,
                           status, attempts, last_error, created_at, updated_at
                    FROM edge_events
                    ORDER BY created_at ASC
                    """
                ).fetchall()
        except sqlite3.Error as exc:
            raise EventOutboxError("The local event queue could not be read.") from exc
        return [self._row_to_event(row) for row in rows]

    def mark_sent(self, edge_event_id: str) -> None:
        self._update_status(edge_event_id=edge_event_id, status="sent", error=None)

    def mark_failed(self, edge_event_id: str, error: str) -> None:
        safe_error = error[:255]
        try:
            with self._connect() as connection:
                connection.execute(
                    """
                    UPDATE edge_events
                    SET status = 'failed',
                        attempts = attempts + 1,
                        last_error = ?,
                        updated_at = ?
                    WHERE edge_event_id = ?
                    """,
                    (safe_error, time.time(), edge_event_id),
                )
        except sqlite3.Error as exc:
            raise EventOutboxError("The local event queue could not be updated.") from exc

    def count_pending(self) -> int:
        try:
            with self._connect() as connection:
                row = connection.execute(
                    "SELECT COUNT(*) FROM edge_events WHERE status IN ('pending', 'failed')"
                ).fetchone()
        except sqlite3.Error as exc:
            raise EventOutboxError("The local event queue could not be read.") from exc
        return int(row[0])

    def _initialize(self) -> None:
        try:
            with self._connect() as connection:
                connection.execute(
                    """
                    CREATE TABLE IF NOT EXISTS edge_events (
                        edge_event_id TEXT PRIMARY KEY,
                        payload_json TEXT NOT NULL,
                        snapshot_path TEXT,
                        clip_path TEXT,
                        status TEXT NOT NULL,
                        attempts INTEGER NOT NULL DEFAULT 0,
                        last_error TEXT,
                        created_at REAL NOT NULL,
                        updated_at REAL NOT NULL
                    )
                    """
                )
        except sqlite3.Error as exc:
            raise EventOutboxError("The local event queue could not be initialized.") from exc

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.path)
        connection.execute("PRAGMA journal_mode=WAL")
        connection.row_factory = sqlite3.Row
        return connection

    def _update_status(self, *, edge_event_id: str, status: str, error: str | None) -> None:
        try:
            with self._connect() as connection:
                connection.execute(
                    """
                    UPDATE edge_events
                    SET status = ?, last_error = ?, updated_at = ?
                    WHERE edge_event_id = ?
                    """,
                    (status, error, time.time(), edge_event_id),
                )
        except sqlite3.Error as exc:
            raise EventOutboxError("The local event queue could not be updated.") from exc

    @staticmethod
    def _row_to_event(row: sqlite3.Row) -> QueuedEvent:
        payload = json.loads(str(row["payload_json"]))
        if not isinstance(payload, dict):
            raise EventOutboxError("The local event queue contains an invalid payload.")
        return QueuedEvent(
            edge_event_id=str(row["edge_event_id"]),
            payload=payload,
            snapshot_path=row["snapshot_path"],
            clip_path=row["clip_path"],
            status=str(row["status"]),
            attempts=int(row["attempts"]),
            last_error=row["last_error"],
            created_at=float(row["created_at"]),
            updated_at=float(row["updated_at"]),
        )
