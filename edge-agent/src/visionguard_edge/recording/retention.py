from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

from visionguard_edge.recording.catalog import RecordingCatalogue
from visionguard_edge.recording.models import RetentionDecision
from visionguard_edge.recording.storage import available_storage_bytes, safe_path


class RecordingRetention:
    def __init__(
        self,
        *,
        root: Path,
        catalogue: RecordingCatalogue,
        reserve_bytes: int,
        batch_size: int,
        storage: Callable[[Path], tuple[int, int]] = available_storage_bytes,
    ) -> None:
        if reserve_bytes < 0 or batch_size < 1:
            raise ValueError("Retention limits are invalid.")
        self.root = root
        self.catalogue = catalogue
        self.reserve_bytes = reserve_bytes
        self.batch_size = batch_size
        self.storage = storage

    def inspect(self, *, now: datetime | None = None) -> list[RetentionDecision]:
        current = now or datetime.now(UTC)
        free, _ = self.storage(self.root)
        projected_free = free
        decisions: list[RetentionDecision] = []
        for segment in self.catalogue.retention_candidates(
            now=current,
            limit=self.batch_size,
        ):
            expired = segment.retention_expires_at <= current
            under_reserve = projected_free < self.reserve_bytes
            if not expired and not under_reserve:
                continue
            reason = "retention_expired" if expired else "storage_reserve"
            decisions.append(
                RetentionDecision(
                    segment_id=segment.segment_id,
                    relative_locator=segment.relative_locator,
                    byte_size=segment.byte_size,
                    reason=reason,
                )
            )
            projected_free += segment.byte_size
        return decisions

    def apply(
        self,
        *,
        dry_run: bool = False,
        now: datetime | None = None,
    ) -> list[RetentionDecision]:
        decisions = self.inspect(now=now)
        if dry_run:
            return decisions
        for decision in decisions:
            path = safe_path(self.root, decision.relative_locator)
            self.catalogue.mark_pending_delete(decision.segment_id)
            try:
                path.unlink(missing_ok=True)
            except OSError:
                # PENDING_DELETE is deliberately recoverable on the next pass.
                continue
            self.catalogue.mark_deleted(decision.segment_id)
        return decisions

    def reserve_available(self) -> bool:
        free, _ = self.storage(self.root)
        return free >= self.reserve_bytes
