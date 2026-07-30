from __future__ import annotations

from dataclasses import dataclass

from visionguard_edge.client import EdgeApiClient, EdgeClientError
from visionguard_edge.identity import DeviceIdentity
from visionguard_edge.recording.catalog import RecordingCatalogue


@dataclass(frozen=True, slots=True)
class RecordingSyncResult:
    submitted: int
    failed: int
    pending: int


class RecordingMetadataSync:
    def __init__(
        self,
        *,
        identity: DeviceIdentity,
        client: EdgeApiClient,
        catalogue: RecordingCatalogue,
        batch_size: int = 100,
    ) -> None:
        self.identity = identity
        self.client = client
        self.catalogue = catalogue
        self.batch_size = batch_size

    def flush(self) -> RecordingSyncResult:
        segments = self.catalogue.pending_sync(limit=self.batch_size)
        if not segments:
            return RecordingSyncResult(0, 0, 0)
        ids = [item.segment_id for item in segments]
        try:
            response = self.client.submit_recording_segments(
                self.identity,
                segments=[item.cloud_payload() for item in segments],
            )
        except EdgeClientError as exc:
            self.catalogue.mark_sync_failed(ids, exc.__class__.__name__)
            return RecordingSyncResult(0, len(ids), len(ids))
        accepted_ids = {
            str(item["edge_segment_id"])
            for item in response.results
            if item.get("status") in {"accepted", "duplicate"}
        }
        self.catalogue.mark_synced([item for item in ids if item in accepted_ids])
        rejected = [item for item in ids if item not in accepted_ids]
        if rejected:
            self.catalogue.mark_sync_failed(rejected, "metadata_rejected")
        return RecordingSyncResult(
            submitted=len(accepted_ids),
            failed=len(rejected),
            pending=len(self.catalogue.pending_sync(limit=self.batch_size)),
        )
