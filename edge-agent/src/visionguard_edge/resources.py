from __future__ import annotations

import hashlib
import os
import shutil
import tempfile
import threading
from dataclasses import dataclass
from pathlib import Path

from PIL import Image

from visionguard_edge.event_outbox import EventOutbox, OutboxStats
from visionguard_edge.rtsp import LocalFrame


class ResourceLimitError(RuntimeError):
    """A local bounded resource cannot safely accept more data."""


@dataclass(frozen=True, slots=True)
class ResourceLimits:
    max_pending_events: int = 10_000
    max_outbox_bytes: int = 512 * 1024 * 1024
    max_media_bytes: int = 2 * 1024 * 1024 * 1024
    max_media_files: int = 20_000
    min_free_disk_bytes: int = 1024 * 1024 * 1024
    delivery_batch_size: int = 100
    sent_retention_seconds: float = 86_400.0

    def __post_init__(self) -> None:
        numeric = (
            self.max_pending_events,
            self.max_outbox_bytes,
            self.max_media_bytes,
            self.max_media_files,
            self.delivery_batch_size,
        )
        if any(value < 1 for value in numeric):
            raise ValueError("Resource limits must be positive.")
        if self.min_free_disk_bytes < 0 or self.sent_retention_seconds < 0:
            raise ValueError("Disk reserve and retention cannot be negative.")


@dataclass(frozen=True, slots=True)
class MediaStoreStats:
    file_count: int
    storage_bytes: int
    free_disk_bytes: int


@dataclass(frozen=True, slots=True)
class ResourceSnapshot:
    outbox: OutboxStats
    media: MediaStoreStats


class BoundedMediaStore:
    """Stores only bounded event evidence; it never records a continuous stream."""

    def __init__(
        self,
        root: Path,
        *,
        max_storage_bytes: int,
        max_files: int,
        min_free_disk_bytes: int,
    ) -> None:
        if max_storage_bytes < 1 or max_files < 1 or min_free_disk_bytes < 0:
            raise ValueError("Media store limits are invalid.")
        self.root = root.resolve()
        self.max_storage_bytes = max_storage_bytes
        self.max_files = max_files
        self.min_free_disk_bytes = min_free_disk_bytes
        self.root.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()

    def write_snapshot(self, *, edge_event_id: str, frame: LocalFrame) -> Path:
        safe_name = hashlib.sha256(edge_event_id.encode("utf-8")).hexdigest()
        destination = self.root / f"{safe_name}.jpg"
        with self._lock:
            if destination.is_file():
                return destination
            stats = self.stats()
            if stats.file_count >= self.max_files:
                raise ResourceLimitError("The event media file limit was reached.")
            if stats.free_disk_bytes < self.min_free_disk_bytes:
                raise ResourceLimitError("The event media disk reserve was reached.")
            image = Image.frombytes("RGB", (frame.width, frame.height), frame.buffer)
            descriptor, raw_path = tempfile.mkstemp(
                prefix=f".{safe_name}.", suffix=".tmp", dir=self.root
            )
            os.close(descriptor)
            temporary = Path(raw_path)
            try:
                image.save(temporary, "JPEG", quality=85, optimize=True)
                projected = stats.storage_bytes + temporary.stat().st_size
                if projected > self.max_storage_bytes:
                    raise ResourceLimitError("The event media storage limit was reached.")
                os.replace(temporary, destination)
            finally:
                temporary.unlink(missing_ok=True)
        return destination

    def delete(self, path: str | Path | None) -> bool:
        if path is None:
            return False
        candidate = Path(path).resolve()
        if candidate.parent != self.root:
            return False
        try:
            candidate.unlink()
        except FileNotFoundError:
            return False
        return True

    def prune_orphans(self, referenced: set[Path]) -> int:
        normalized = {path.resolve() for path in referenced}
        removed = 0
        with self._lock:
            for candidate in self.root.glob("*"):
                if candidate.is_file() and candidate.resolve() not in normalized:
                    candidate.unlink(missing_ok=True)
                    removed += 1
        return removed

    def stats(self) -> MediaStoreStats:
        file_count = 0
        storage_bytes = 0
        for candidate in self.root.glob("*"):
            try:
                if candidate.is_file():
                    file_count += 1
                    storage_bytes += candidate.stat().st_size
            except FileNotFoundError:
                continue
        free_disk_bytes = shutil.disk_usage(self.root).free
        return MediaStoreStats(file_count, storage_bytes, free_disk_bytes)


def resource_snapshot(outbox: EventOutbox, media_store: BoundedMediaStore) -> ResourceSnapshot:
    return ResourceSnapshot(outbox=outbox.stats(), media=media_store.stats())
