from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path

from visionguard_edge.client import EdgeApiClient, EdgeClientError, EdgeTemporaryError
from visionguard_edge.event_outbox import EventOutbox, QueuedEvent
from visionguard_edge.identity import DeviceIdentity
from visionguard_edge.resources import BoundedMediaStore


@dataclass(frozen=True, slots=True)
class DeliveryResult:
    sent: int
    failed: int
    deferred: int
    pruned: int


class EventDeliveryService:
    """Checkpointed, idempotent event delivery for intermittent cloud links."""

    def __init__(
        self,
        *,
        identity: DeviceIdentity,
        client: EdgeApiClient,
        outbox: EventOutbox,
        media_store: BoundedMediaStore | None = None,
        batch_size: int = 100,
        sent_retention_seconds: float = 86_400.0,
    ) -> None:
        if batch_size < 1 or batch_size > 1000:
            raise ValueError("Delivery batch size must be between 1 and 1000.")
        self.identity = identity
        self.client = client
        self.outbox = outbox
        self.media_store = media_store
        self.batch_size = batch_size
        self.sent_retention_seconds = sent_retention_seconds

    def flush(self) -> DeliveryResult:
        sent = 0
        failed = 0
        queued = self.outbox.pending(limit=self.batch_size)
        for event in queued:
            try:
                self._deliver(event)
            except (EdgeTemporaryError, EdgeClientError, OSError) as exc:
                self.outbox.mark_failed(event.edge_event_id, _safe_error(exc))
                failed += 1
            else:
                sent += 1
        pruned = self.outbox.prune_sent(
            older_than_seconds=self.sent_retention_seconds,
            limit=self.batch_size,
        )
        return DeliveryResult(
            sent=sent,
            failed=failed,
            deferred=max(0, self.outbox.count_pending() - failed),
            pruned=pruned,
        )

    def _deliver(self, event: QueuedEvent) -> None:
        cloud_event_id = event.cloud_event_id
        if cloud_event_id is None:
            ingestion = self.client.ingest_event(self.identity, payload=event.payload)
            raw_event_id = ingestion.event.get("id")
            if not isinstance(raw_event_id, str) or not raw_event_id:
                raise EdgeClientError("The event ingestion response was incomplete.")
            cloud_event_id = raw_event_id
            self.outbox.mark_cloud_event(event.edge_event_id, cloud_event_id)

        if event.snapshot_path and not event.snapshot_uploaded:
            self._upload(cloud_event_id, "snapshot", Path(event.snapshot_path))
            self.outbox.mark_media_uploaded(event.edge_event_id, "snapshot")
        if event.clip_path and not event.clip_uploaded:
            self._upload(cloud_event_id, "clip", Path(event.clip_path))
            self.outbox.mark_media_uploaded(event.edge_event_id, "clip")

        self.outbox.mark_sent(event.edge_event_id)
        if self.media_store is not None:
            self.media_store.delete(event.snapshot_path)
            self.media_store.delete(event.clip_path)
        self.outbox.clear_media_paths(event.edge_event_id)

    def _upload(self, event_id: str, media_type: str, path: Path) -> None:
        if not path.is_file():
            raise EdgeClientError("Event media file was not found.")
        content_type = content_type_for(media_type=media_type, path=path)
        upload = self.client.create_media_upload(
            self.identity,
            event_id=event_id,
            media_type=media_type,
            content_type=content_type,
            expected_size_bytes=path.stat().st_size,
        )
        self.client.upload_media_file(
            upload_url=upload.upload_url,
            file_path=str(path),
            content_type=content_type,
        )
        self.client.complete_media_upload(
            self.identity,
            event_id=event_id,
            media_id=upload.id,
            checksum=_sha256(path),
        )


def content_type_for(*, media_type: str, path: Path) -> str:
    suffix = path.suffix.lower()
    if media_type == "clip":
        if suffix != ".mp4":
            raise EdgeClientError("Event clip media must be an MP4 file.")
        return "video/mp4"
    if suffix in {".jpg", ".jpeg"}:
        return "image/jpeg"
    if suffix == ".png":
        return "image/png"
    if suffix == ".webp":
        return "image/webp"
    raise EdgeClientError("Event snapshot media must be JPEG, PNG, or WebP.")


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(64 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _safe_error(exc: Exception) -> str:
    if isinstance(exc, EdgeTemporaryError):
        return "cloud_temporarily_unavailable"
    if isinstance(exc, EdgeClientError):
        return "cloud_delivery_rejected"
    return "local_media_unavailable"
