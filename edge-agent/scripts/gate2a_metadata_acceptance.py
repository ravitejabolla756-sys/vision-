from __future__ import annotations

import argparse
import json
import os
import uuid
from pathlib import Path

from pydantic import SecretStr

from visionguard_edge.client import EdgeApiClient
from visionguard_edge.identity import DeviceIdentity
from visionguard_edge.recording.catalog import RecordingCatalogue
from visionguard_edge.recording.sync import RecordingMetadataSync

EDGE_DEVICE_ID = uuid.UUID("30000000-0000-0000-0000-000000000001")


def _synthetic_edge_secret() -> str:
    secret = os.getenv("VISIONOS_GATE2A_SYNTHETIC_EDGE_SECRET")
    if not secret:
        raise SystemExit("Set the ephemeral Gate 2A Edge acceptance secret.")
    return secret


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--catalogue", type=Path, required=True)
    parser.add_argument("--backend-url", required=True)
    args = parser.parse_args()

    catalogue = RecordingCatalogue(args.catalogue.resolve())
    identity = DeviceIdentity(
        device_id=str(EDGE_DEVICE_ID),
        credential=SecretStr(f"{EDGE_DEVICE_ID}.{_synthetic_edge_secret()}"),
        heartbeat_interval_seconds=30,
    )
    before = catalogue.stats()["sync_backlog"]
    offline = RecordingMetadataSync(
        identity=identity,
        client=EdgeApiClient(base_url="http://127.0.0.1:9/api/v1", timeout_seconds=0.2),
        catalogue=catalogue,
    ).flush()
    recovered = RecordingMetadataSync(
        identity=identity,
        client=EdgeApiClient(base_url=args.backend_url, timeout_seconds=10),
        catalogue=catalogue,
    ).flush()
    duplicate_retry = RecordingMetadataSync(
        identity=identity,
        client=EdgeApiClient(base_url=args.backend_url, timeout_seconds=10),
        catalogue=catalogue,
    ).flush()

    if offline.failed != before or recovered.submitted != before:
        raise SystemExit(
            "The catalogue did not preserve and recover the complete metadata backlog."
        )
    if recovered.failed or recovered.pending or duplicate_retry.submitted:
        raise SystemExit("Metadata recovery was not complete and idempotent.")
    print(
        json.dumps(
            {
                "initial_backlog": before,
                "offline_failed": offline.failed,
                "recovered_submitted": recovered.submitted,
                "remaining_backlog": recovered.pending,
                "duplicate_retry_submitted": duplicate_retry.submitted,
            },
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
