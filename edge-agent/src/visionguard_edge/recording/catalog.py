from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

from visionguard_edge.recording.models import (
    CameraRecordingSpec,
    GapReason,
    RecoveryState,
    SegmentProbe,
    SegmentRecord,
    SegmentState,
    SyncState,
    ValidationState,
)


class RecordingCatalogueError(RuntimeError):
    pass


class SegmentOverlapError(RecordingCatalogueError):
    pass


SCHEMA_VERSION = 1


def _utc(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("Recording timestamps must include a timezone.")
    return value.astimezone(UTC)


class RecordingCatalogue:
    def __init__(self, path: Path) -> None:
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def begin_segment(
        self,
        *,
        segment_id: str,
        spec: CameraRecordingSpec,
        started_at: datetime,
        planned_end_at: datetime,
        relative_locator: str,
        retention_expires_at: datetime,
    ) -> bool:
        start = _utc(started_at)
        end = _utc(planned_end_at)
        if end <= start:
            raise ValueError("Segment end must follow its start.")
        now = datetime.now(UTC).isoformat()
        try:
            with self._transaction() as connection:
                existing = connection.execute(
                    "SELECT segment_id FROM recording_segments WHERE segment_id = ?",
                    (segment_id,),
                ).fetchone()
                if existing is not None:
                    return False
                overlap = connection.execute(
                    """
                    SELECT segment_id FROM recording_segments
                    WHERE camera_id = ?
                      AND state NOT IN ('DELETED', 'FAILED', 'QUARANTINED')
                      AND started_at < ? AND ended_at > ?
                    LIMIT 1
                    """,
                    (str(spec.camera_id), end.isoformat(), start.isoformat()),
                ).fetchone()
                if overlap is not None:
                    raise SegmentOverlapError(
                        "A recording segment already covers this camera time range."
                    )
                connection.execute(
                    """
                    INSERT INTO recording_segments (
                        segment_id, organization_id, site_id, edge_device_id, camera_id,
                        started_at, ended_at, duration_ms, byte_size, relative_locator,
                        state, validation_state, sync_state, retention_expires_at,
                        protected, evidence_linked, legal_hold, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, 0, 0, ?, 'WRITING', 'PENDING',
                              'NOT_APPLICABLE', ?, 0, 0, 0, ?, ?)
                    """,
                    (
                        segment_id,
                        str(spec.organization_id),
                        str(spec.site_id),
                        str(spec.edge_device_id),
                        str(spec.camera_id),
                        start.isoformat(),
                        end.isoformat(),
                        relative_locator,
                        _utc(retention_expires_at).isoformat(),
                        now,
                        now,
                    ),
                )
                return True
        except sqlite3.Error as exc:
            raise RecordingCatalogueError("The recording catalogue could not be updated.") from exc

    def finalize_segment(
        self,
        *,
        segment_id: str,
        ended_at: datetime,
        probe: SegmentProbe,
        byte_size: int,
        checksum_sha256: str,
    ) -> None:
        ended = _utc(ended_at)
        finalized = datetime.now(UTC).isoformat()
        self._update(
            """
            ended_at = ?, duration_ms = ?, codec = ?, container = ?, width = ?, height = ?,
            byte_size = ?, checksum_sha256 = ?, state = 'AVAILABLE',
            validation_state = 'VERIFIED', sync_state = 'PENDING',
            finalized_at = ?, failure_reason = NULL
            """,
            (
                ended.isoformat(),
                round(probe.duration_seconds * 1000),
                probe.codec,
                probe.container,
                probe.width,
                probe.height,
                byte_size,
                checksum_sha256,
                finalized,
            ),
            segment_id,
        )

    def mark_segment(
        self,
        segment_id: str,
        *,
        state: SegmentState,
        validation: ValidationState,
        reason: str | None,
    ) -> None:
        sync = (
            SyncState.PENDING.value
            if state is SegmentState.AVAILABLE and validation is ValidationState.VERIFIED
            else SyncState.NOT_APPLICABLE.value
        )
        self._update(
            "state = ?, validation_state = ?, sync_state = ?, failure_reason = ?",
            (state.value, validation.value, sync, _safe_reason(reason)),
            segment_id,
        )

    def get(self, segment_id: str) -> SegmentRecord | None:
        try:
            with self._connect() as connection:
                row = connection.execute(
                    "SELECT * FROM recording_segments WHERE segment_id = ?",
                    (segment_id,),
                ).fetchone()
        except sqlite3.Error as exc:
            raise RecordingCatalogueError("The recording catalogue could not be read.") from exc
        return None if row is None else self._record(row)

    def relocate(self, segment_id: str, relative_locator: str) -> None:
        self._update("relative_locator = ?", (relative_locator,), segment_id)

    def list_camera(
        self,
        camera_id: str,
        *,
        include_deleted: bool = False,
        limit: int = 1000,
    ) -> list[SegmentRecord]:
        state_filter = "" if include_deleted else "AND state != 'DELETED'"
        try:
            with self._connect() as connection:
                rows = connection.execute(
                    f"""
                    SELECT * FROM recording_segments
                    WHERE camera_id = ? {state_filter}
                    ORDER BY started_at ASC LIMIT ?
                    """,
                    (camera_id, limit),
                ).fetchall()
        except sqlite3.Error as exc:
            raise RecordingCatalogueError("The recording catalogue could not be read.") from exc
        return [self._record(row) for row in rows]

    def pending_sync(self, *, limit: int = 100) -> list[SegmentRecord]:
        try:
            with self._connect() as connection:
                rows = connection.execute(
                    """
                    SELECT * FROM recording_segments
                    WHERE state = 'AVAILABLE' AND validation_state = 'VERIFIED'
                      AND sync_state IN ('PENDING', 'FAILED')
                    ORDER BY started_at ASC LIMIT ?
                    """,
                    (limit,),
                ).fetchall()
        except sqlite3.Error as exc:
            raise RecordingCatalogueError("The recording catalogue could not be read.") from exc
        return [self._record(row) for row in rows]

    def mark_synced(self, segment_ids: list[str]) -> None:
        if not segment_ids:
            return
        placeholders = ",".join("?" for _ in segment_ids)
        try:
            with self._transaction() as connection:
                connection.execute(
                    f"""
                    UPDATE recording_segments
                    SET sync_state = 'SYNCED', sync_error = NULL, updated_at = ?
                    WHERE segment_id IN ({placeholders})
                    """,
                    (datetime.now(UTC).isoformat(), *segment_ids),
                )
        except sqlite3.Error as exc:
            raise RecordingCatalogueError("The recording catalogue could not be updated.") from exc

    def mark_sync_failed(self, segment_ids: list[str], reason: str) -> None:
        if not segment_ids:
            return
        placeholders = ",".join("?" for _ in segment_ids)
        try:
            with self._transaction() as connection:
                connection.execute(
                    f"""
                    UPDATE recording_segments SET sync_state = 'FAILED',
                        sync_attempts = sync_attempts + 1, sync_error = ?, updated_at = ?
                    WHERE segment_id IN ({placeholders})
                    """,
                    (
                        _safe_reason(reason),
                        datetime.now(UTC).isoformat(),
                        *segment_ids,
                    ),
                )
        except sqlite3.Error as exc:
            raise RecordingCatalogueError("The recording catalogue could not be updated.") from exc

    def open_gap(
        self,
        *,
        gap_id: str,
        spec: CameraRecordingSpec,
        started_at: datetime,
        reason: GapReason,
        detection_source: str,
        related_segment_id: str | None = None,
    ) -> bool:
        now = datetime.now(UTC).isoformat()
        try:
            with self._transaction() as connection:
                cursor = connection.execute(
                    """
                    INSERT OR IGNORE INTO recording_gaps (
                        gap_id, organization_id, site_id, edge_device_id, camera_id,
                        started_at, reason, detection_source, recovery_state,
                        related_segment_id, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'OPEN', ?, ?, ?)
                    """,
                    (
                        gap_id,
                        str(spec.organization_id),
                        str(spec.site_id),
                        str(spec.edge_device_id),
                        str(spec.camera_id),
                        _utc(started_at).isoformat(),
                        reason.value,
                        detection_source[:80],
                        related_segment_id,
                        now,
                        now,
                    ),
                )
                return cursor.rowcount > 0
        except sqlite3.Error as exc:
            raise RecordingCatalogueError("The recording gap could not be recorded.") from exc

    def close_open_gaps(
        self,
        *,
        camera_id: str,
        ended_at: datetime,
        recovery_state: RecoveryState,
        related_segment_id: str | None = None,
    ) -> int:
        try:
            with self._transaction() as connection:
                cursor = connection.execute(
                    """
                    UPDATE recording_gaps
                    SET ended_at = ?, recovery_state = ?, related_segment_id =
                        COALESCE(?, related_segment_id), updated_at = ?
                    WHERE camera_id = ? AND recovery_state = 'OPEN'
                    """,
                    (
                        _utc(ended_at).isoformat(),
                        recovery_state.value,
                        related_segment_id,
                        datetime.now(UTC).isoformat(),
                        camera_id,
                    ),
                )
                return cursor.rowcount
        except sqlite3.Error as exc:
            raise RecordingCatalogueError("The recording gap could not be updated.") from exc

    def set_protection(
        self,
        segment_id: str,
        *,
        protected: bool = False,
        evidence_linked: bool = False,
        legal_hold: bool = False,
    ) -> None:
        self._update(
            "protected = ?, evidence_linked = ?, legal_hold = ?",
            (int(protected), int(evidence_linked), int(legal_hold)),
            segment_id,
        )

    def list_gaps(self, *, camera_id: str) -> list[dict[str, object]]:
        try:
            with self._connect() as connection:
                rows = connection.execute(
                    "SELECT * FROM recording_gaps WHERE camera_id = ? ORDER BY started_at",
                    (camera_id,),
                ).fetchall()
        except sqlite3.Error as exc:
            raise RecordingCatalogueError("The recording catalogue could not be read.") from exc
        return [dict(row) for row in rows]

    def retention_candidates(self, *, now: datetime, limit: int) -> list[SegmentRecord]:
        try:
            with self._connect() as connection:
                rows = connection.execute(
                    """
                    SELECT * FROM recording_segments
                    WHERE state = 'AVAILABLE' AND protected = 0
                      AND evidence_linked = 0 AND legal_hold = 0
                    ORDER BY
                      CASE WHEN retention_expires_at <= ? THEN 0 ELSE 1 END,
                      started_at ASC
                    LIMIT ?
                    """,
                    (_utc(now).isoformat(), limit),
                ).fetchall()
        except sqlite3.Error as exc:
            raise RecordingCatalogueError("The recording catalogue could not be read.") from exc
        return [self._record(row) for row in rows]

    def mark_pending_delete(self, segment_id: str) -> None:
        self._update(
            "state = 'PENDING_DELETE', sync_state = 'NOT_APPLICABLE'",
            (),
            segment_id,
        )

    def mark_deleted(self, segment_id: str) -> None:
        self._update(
            "state = 'DELETED', deleted_at = ?, failure_reason = NULL",
            (datetime.now(UTC).isoformat(),),
            segment_id,
        )

    def stats(self) -> dict[str, int]:
        try:
            with self._connect() as connection:
                row = connection.execute(
                    """
                    SELECT
                      SUM(CASE WHEN state = 'AVAILABLE' THEN byte_size ELSE 0 END),
                      SUM(CASE WHEN state IN ('CORRUPT', 'QUARANTINED') THEN 1 ELSE 0 END),
                      SUM(CASE WHEN sync_state IN ('PENDING', 'FAILED') THEN 1 ELSE 0 END),
                      SUM(CASE WHEN state = 'WRITING' THEN 1 ELSE 0 END)
                    FROM recording_segments
                    """
                ).fetchone()
        except sqlite3.Error as exc:
            raise RecordingCatalogueError("The recording catalogue could not be read.") from exc
        return {
            "bytes_recorded": int(row[0] or 0),
            "corrupt_or_quarantined": int(row[1] or 0),
            "sync_backlog": int(row[2] or 0),
            "writing": int(row[3] or 0),
        }

    def writing_segments(self) -> list[SegmentRecord]:
        try:
            with self._connect() as connection:
                rows = connection.execute(
                    "SELECT * FROM recording_segments WHERE state = 'WRITING'"
                ).fetchall()
        except sqlite3.Error as exc:
            raise RecordingCatalogueError("The recording catalogue could not be read.") from exc
        return [self._record(row) for row in rows]

    def known_locators(self, camera_id: str) -> set[str]:
        try:
            with self._connect() as connection:
                rows = connection.execute(
                    "SELECT relative_locator FROM recording_segments WHERE camera_id = ?",
                    (camera_id,),
                ).fetchall()
        except sqlite3.Error as exc:
            raise RecordingCatalogueError("The recording catalogue could not be read.") from exc
        return {str(row[0]) for row in rows}

    def _initialize(self) -> None:
        try:
            with self._transaction() as connection:
                connection.execute(
                    """
                    CREATE TABLE IF NOT EXISTS recording_catalogue_meta (
                        key TEXT PRIMARY KEY, value TEXT NOT NULL
                    )
                    """
                )
                connection.execute(
                    """
                    CREATE TABLE IF NOT EXISTS recording_segments (
                        segment_id TEXT PRIMARY KEY,
                        organization_id TEXT NOT NULL, site_id TEXT NOT NULL,
                        edge_device_id TEXT NOT NULL, camera_id TEXT NOT NULL,
                        started_at TEXT NOT NULL, ended_at TEXT NOT NULL,
                        duration_ms INTEGER NOT NULL DEFAULT 0,
                        codec TEXT, container TEXT, width INTEGER, height INTEGER,
                        byte_size INTEGER NOT NULL DEFAULT 0, checksum_sha256 TEXT,
                        relative_locator TEXT NOT NULL UNIQUE, state TEXT NOT NULL,
                        validation_state TEXT NOT NULL, sync_state TEXT NOT NULL,
                        retention_expires_at TEXT NOT NULL,
                        protected INTEGER NOT NULL DEFAULT 0,
                        evidence_linked INTEGER NOT NULL DEFAULT 0,
                        legal_hold INTEGER NOT NULL DEFAULT 0,
                        failure_reason TEXT, sync_error TEXT,
                        sync_attempts INTEGER NOT NULL DEFAULT 0,
                        created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
                        finalized_at TEXT, deleted_at TEXT
                    )
                    """
                )
                connection.execute(
                    """
                    CREATE TABLE IF NOT EXISTS recording_gaps (
                        gap_id TEXT PRIMARY KEY,
                        organization_id TEXT NOT NULL, site_id TEXT NOT NULL,
                        edge_device_id TEXT NOT NULL, camera_id TEXT NOT NULL,
                        started_at TEXT NOT NULL, ended_at TEXT, reason TEXT NOT NULL,
                        detection_source TEXT NOT NULL, recovery_state TEXT NOT NULL,
                        related_segment_id TEXT, created_at TEXT NOT NULL, updated_at TEXT NOT NULL
                    )
                    """
                )
                connection.execute(
                    "CREATE INDEX IF NOT EXISTS ix_recording_segments_camera_time "
                    "ON recording_segments(camera_id, started_at, ended_at)"
                )
                connection.execute(
                    "CREATE INDEX IF NOT EXISTS ix_recording_segments_sync "
                    "ON recording_segments(sync_state, started_at)"
                )
                connection.execute(
                    "CREATE INDEX IF NOT EXISTS ix_recording_gaps_camera_time "
                    "ON recording_gaps(camera_id, started_at)"
                )
                connection.execute(
                    "INSERT OR REPLACE INTO recording_catalogue_meta(key, value) VALUES "
                    "('schema_version', ?)",
                    (str(SCHEMA_VERSION),),
                )
        except sqlite3.Error as exc:
            raise RecordingCatalogueError(
                "The recording catalogue could not be initialized."
            ) from exc

    @contextmanager
    def _transaction(self) -> Iterator[sqlite3.Connection]:
        connection = self._connect()
        try:
            connection.execute("BEGIN IMMEDIATE")
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.path, timeout=5.0)
        connection.execute("PRAGMA journal_mode=WAL")
        connection.execute("PRAGMA synchronous=FULL")
        connection.execute("PRAGMA foreign_keys=ON")
        connection.execute("PRAGMA busy_timeout=5000")
        connection.row_factory = sqlite3.Row
        return connection

    def _update(self, fields: str, values: tuple[object, ...], segment_id: str) -> None:
        try:
            with self._transaction() as connection:
                cursor = connection.execute(
                    f"UPDATE recording_segments SET {fields}, updated_at = ? WHERE segment_id = ?",
                    (*values, datetime.now(UTC).isoformat(), segment_id),
                )
                if cursor.rowcount != 1:
                    raise RecordingCatalogueError("Recording segment was not found.")
        except sqlite3.Error as exc:
            raise RecordingCatalogueError("The recording catalogue could not be updated.") from exc

    @staticmethod
    def _record(row: sqlite3.Row) -> SegmentRecord:
        return SegmentRecord(
            segment_id=str(row["segment_id"]),
            organization_id=str(row["organization_id"]),
            site_id=str(row["site_id"]),
            edge_device_id=str(row["edge_device_id"]),
            camera_id=str(row["camera_id"]),
            started_at=datetime.fromisoformat(str(row["started_at"])),
            ended_at=datetime.fromisoformat(str(row["ended_at"])),
            duration_ms=int(row["duration_ms"]),
            codec=row["codec"],
            container=row["container"],
            width=None if row["width"] is None else int(row["width"]),
            height=None if row["height"] is None else int(row["height"]),
            byte_size=int(row["byte_size"]),
            checksum_sha256=row["checksum_sha256"],
            relative_locator=str(row["relative_locator"]),
            state=SegmentState(str(row["state"])),
            validation_state=ValidationState(str(row["validation_state"])),
            sync_state=SyncState(str(row["sync_state"])),
            retention_expires_at=datetime.fromisoformat(str(row["retention_expires_at"])),
            protected=bool(row["protected"]),
            evidence_linked=bool(row["evidence_linked"]),
            legal_hold=bool(row["legal_hold"]),
            failure_reason=row["failure_reason"],
            created_at=datetime.fromisoformat(str(row["created_at"])),
            finalized_at=(
                None
                if row["finalized_at"] is None
                else datetime.fromisoformat(str(row["finalized_at"]))
            ),
            deleted_at=(
                None
                if row["deleted_at"] is None
                else datetime.fromisoformat(str(row["deleted_at"]))
            ),
            sync_attempts=int(row["sync_attempts"]),
        )


def _safe_reason(reason: str | None) -> str | None:
    if reason is None:
        return None
    return reason.replace("\r", " ").replace("\n", " ")[:255]
