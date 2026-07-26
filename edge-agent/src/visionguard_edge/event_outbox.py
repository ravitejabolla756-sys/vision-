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


class EventOutboxCapacityError(EventOutboxError):
    pass


@dataclass(slots=True)
class QueuedEvent:
    edge_event_id: str
    payload: dict[str, Any]
    snapshot_path: str | None
    clip_path: str | None
    cloud_event_id: str | None
    snapshot_uploaded: bool
    clip_uploaded: bool
    status: str
    attempts: int
    last_error: str | None
    created_at: float
    updated_at: float


@dataclass(frozen=True, slots=True)
class OutboxStats:
    pending_count: int
    failed_count: int
    sent_count: int
    storage_bytes: int
    oldest_pending_age_seconds: float | None


def default_outbox_path() -> Path:
    if os.name == "nt":
        base = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
        return base / "VisionGuard" / "edge-agent" / "outbox.sqlite3"
    base = Path(os.environ.get("XDG_STATE_HOME", Path.home() / ".local" / "state"))
    return base / "visionguard" / "edge-agent" / "outbox.sqlite3"


class EventOutbox:
    def __init__(
        self,
        path: Path | None = None,
        *,
        max_pending_events: int = 10_000,
        max_storage_bytes: int = 512 * 1024 * 1024,
    ) -> None:
        if max_pending_events < 1 or max_storage_bytes < 1024 * 1024:
            raise ValueError("Event outbox limits are too small.")
        self.path = path or default_outbox_path()
        self.max_pending_events = max_pending_events
        self.max_storage_bytes = max_storage_bytes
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
        serialized = json.dumps(payload, separators=(",", ":"), sort_keys=True)
        try:
            with self._connect() as connection:
                connection.execute("BEGIN IMMEDIATE")
                existing = connection.execute(
                    "SELECT 1 FROM edge_events WHERE edge_event_id = ?",
                    (edge_event_id,),
                ).fetchone()
                if existing is not None:
                    return False
                pending_count = int(
                    connection.execute(
                        "SELECT COUNT(*) FROM edge_events WHERE status IN ('pending', 'failed')"
                    ).fetchone()[0]
                )
                if pending_count >= self.max_pending_events:
                    raise EventOutboxCapacityError("The local event queue reached its event limit.")
                if self.storage_bytes() + len(serialized.encode("utf-8")) > self.max_storage_bytes:
                    raise EventOutboxCapacityError("The local event queue reached its disk limit.")
                connection.execute(
                    """
                    INSERT INTO edge_events (
                        edge_event_id, payload_json, snapshot_path, clip_path,
                        cloud_event_id, snapshot_uploaded, clip_uploaded,
                        status, attempts, created_at, updated_at
                    )
                    VALUES (?, ?, ?, ?, NULL, 0, 0, 'pending', 0, ?, ?)
                    """,
                    (
                        edge_event_id,
                        serialized,
                        snapshot_path,
                        clip_path,
                        now,
                        now,
                    ),
                )
                return True
        except EventOutboxCapacityError:
            raise
        except sqlite3.Error as exc:
            raise EventOutboxError("The local event queue could not be updated.") from exc

    def contains(self, edge_event_id: str) -> bool:
        try:
            with self._connect() as connection:
                row = connection.execute(
                    "SELECT 1 FROM edge_events WHERE edge_event_id = ?",
                    (edge_event_id,),
                ).fetchone()
        except sqlite3.Error as exc:
            raise EventOutboxError("The local event queue could not be read.") from exc
        return row is not None

    def pending(self, *, limit: int = 100) -> list[QueuedEvent]:
        if limit < 1 or limit > 1000:
            raise ValueError("Pending event batch size must be between 1 and 1000.")
        try:
            with self._connect() as connection:
                rows = connection.execute(
                    """
                    SELECT edge_event_id, payload_json, snapshot_path, clip_path,
                           cloud_event_id, snapshot_uploaded, clip_uploaded,
                           status, attempts, last_error, created_at, updated_at
                    FROM edge_events
                    WHERE status IN ('pending', 'failed')
                    ORDER BY created_at ASC
                    LIMIT ?
                    """,
                    (limit,),
                ).fetchall()
        except sqlite3.Error as exc:
            raise EventOutboxError("The local event queue could not be read.") from exc
        return [self._row_to_event(row) for row in rows]

    def list_all(self, *, limit: int = 1000) -> list[QueuedEvent]:
        if limit < 1 or limit > 10_000:
            raise ValueError("Event list limit must be between 1 and 10000.")
        try:
            with self._connect() as connection:
                rows = connection.execute(
                    """
                    SELECT edge_event_id, payload_json, snapshot_path, clip_path,
                           cloud_event_id, snapshot_uploaded, clip_uploaded,
                           status, attempts, last_error, created_at, updated_at
                    FROM edge_events
                    ORDER BY created_at ASC
                    LIMIT ?
                    """,
                    (limit,),
                ).fetchall()
        except sqlite3.Error as exc:
            raise EventOutboxError("The local event queue could not be read.") from exc
        return [self._row_to_event(row) for row in rows]

    def mark_cloud_event(self, edge_event_id: str, cloud_event_id: str) -> None:
        self._update_fields(
            edge_event_id,
            "cloud_event_id = ?, status = 'pending', last_error = NULL",
            (cloud_event_id,),
        )

    def mark_media_uploaded(self, edge_event_id: str, media_type: str) -> None:
        if media_type not in {"snapshot", "clip"}:
            raise ValueError("Unsupported event media type.")
        column = "snapshot_uploaded" if media_type == "snapshot" else "clip_uploaded"
        self._update_fields(edge_event_id, f"{column} = 1, last_error = NULL", ())

    def mark_sent(self, edge_event_id: str) -> None:
        self._update_fields(
            edge_event_id,
            "status = 'sent', last_error = NULL",
            (),
        )

    def mark_failed(self, edge_event_id: str, error: str) -> None:
        safe_error = error[:255]
        self._update_fields(
            edge_event_id,
            "status = 'failed', attempts = attempts + 1, last_error = ?",
            (safe_error,),
        )

    def clear_media_paths(self, edge_event_id: str) -> None:
        self._update_fields(
            edge_event_id,
            "snapshot_path = NULL, clip_path = NULL",
            (),
        )

    def count_pending(self) -> int:
        stats = self.stats()
        return stats.pending_count + stats.failed_count

    def stats(self) -> OutboxStats:
        try:
            with self._connect() as connection:
                row = connection.execute(
                    """
                    SELECT
                        SUM(CASE WHEN status = 'pending' THEN 1 ELSE 0 END),
                        SUM(CASE WHEN status = 'failed' THEN 1 ELSE 0 END),
                        SUM(CASE WHEN status = 'sent' THEN 1 ELSE 0 END),
                        MIN(CASE WHEN status IN ('pending', 'failed') THEN created_at END)
                    FROM edge_events
                    """
                ).fetchone()
        except sqlite3.Error as exc:
            raise EventOutboxError("The local event queue could not be read.") from exc
        oldest = None if row[3] is None else max(0.0, time.time() - float(row[3]))
        return OutboxStats(
            pending_count=int(row[0] or 0),
            failed_count=int(row[1] or 0),
            sent_count=int(row[2] or 0),
            storage_bytes=self.storage_bytes(),
            oldest_pending_age_seconds=oldest,
        )

    def storage_bytes(self) -> int:
        total = 0
        for suffix in ("", "-wal", "-shm"):
            candidate = Path(f"{self.path}{suffix}")
            try:
                total += candidate.stat().st_size
            except FileNotFoundError:
                pass
        return total

    def referenced_media_paths(self) -> set[Path]:
        try:
            with self._connect() as connection:
                rows = connection.execute(
                    "SELECT snapshot_path, clip_path FROM edge_events WHERE status != 'sent'"
                ).fetchall()
        except sqlite3.Error as exc:
            raise EventOutboxError("The local event queue could not be read.") from exc
        return {
            Path(value)
            for row in rows
            for value in (row[0], row[1])
            if isinstance(value, str) and value
        }

    def prune_sent(self, *, older_than_seconds: float, limit: int = 1000) -> int:
        cutoff = time.time() - max(0.0, older_than_seconds)
        try:
            with self._connect() as connection:
                cursor = connection.execute(
                    """
                    DELETE FROM edge_events
                    WHERE edge_event_id IN (
                        SELECT edge_event_id FROM edge_events
                        WHERE status = 'sent' AND updated_at < ?
                        ORDER BY updated_at ASC
                        LIMIT ?
                    )
                    """,
                    (cutoff, limit),
                )
                return cursor.rowcount
        except sqlite3.Error as exc:
            raise EventOutboxError("The local event queue could not be pruned.") from exc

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
                        cloud_event_id TEXT,
                        snapshot_uploaded INTEGER NOT NULL DEFAULT 0,
                        clip_uploaded INTEGER NOT NULL DEFAULT 0,
                        status TEXT NOT NULL,
                        attempts INTEGER NOT NULL DEFAULT 0,
                        last_error TEXT,
                        created_at REAL NOT NULL,
                        updated_at REAL NOT NULL
                    )
                    """
                )
                self._ensure_column(connection, "cloud_event_id", "TEXT")
                self._ensure_column(
                    connection,
                    "snapshot_uploaded",
                    "INTEGER NOT NULL DEFAULT 0",
                )
                self._ensure_column(
                    connection,
                    "clip_uploaded",
                    "INTEGER NOT NULL DEFAULT 0",
                )
                connection.execute(
                    "CREATE INDEX IF NOT EXISTS ix_edge_events_status_created "
                    "ON edge_events(status, created_at)"
                )
        except sqlite3.Error as exc:
            raise EventOutboxError("The local event queue could not be initialized.") from exc

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.path, timeout=5.0)
        connection.execute("PRAGMA journal_mode=WAL")
        connection.execute("PRAGMA busy_timeout=5000")
        connection.execute("PRAGMA journal_size_limit=16777216")
        connection.row_factory = sqlite3.Row
        return connection

    def _update_fields(self, edge_event_id: str, fields: str, values: tuple[object, ...]) -> None:
        try:
            with self._connect() as connection:
                connection.execute(
                    f"UPDATE edge_events SET {fields}, updated_at = ? WHERE edge_event_id = ?",
                    (*values, time.time(), edge_event_id),
                )
        except sqlite3.Error as exc:
            raise EventOutboxError("The local event queue could not be updated.") from exc

    @staticmethod
    def _ensure_column(connection: sqlite3.Connection, name: str, definition: str) -> None:
        columns = {str(row[1]) for row in connection.execute("PRAGMA table_info(edge_events)")}
        if name not in columns:
            connection.execute(f"ALTER TABLE edge_events ADD COLUMN {name} {definition}")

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
            cloud_event_id=row["cloud_event_id"],
            snapshot_uploaded=bool(row["snapshot_uploaded"]),
            clip_uploaded=bool(row["clip_uploaded"]),
            status=str(row["status"]),
            attempts=int(row["attempts"]),
            last_error=row["last_error"],
            created_at=float(row["created_at"]),
            updated_at=float(row["updated_at"]),
        )
