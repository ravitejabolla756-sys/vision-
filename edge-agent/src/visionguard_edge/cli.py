from __future__ import annotations

import argparse
import getpass
import json
import socket
import sys
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from pydantic import SecretStr

from visionguard_edge import __version__
from visionguard_edge.client import (
    EdgeApiClient,
    EdgeAuthenticationError,
    EdgeClientError,
    EdgeTemporaryError,
)
from visionguard_edge.config import EdgeSettings, get_settings
from visionguard_edge.config_cache import (
    ConfigCacheError,
    ConfigCacheStore,
    EdgeConfigCache,
)
from visionguard_edge.event_outbox import (
    EventOutbox,
    EventOutboxError,
    QueuedEvent,
    default_outbox_path,
)
from visionguard_edge.identity import (
    AlreadyPairedError,
    DeviceIdentity,
    IdentityError,
    IdentityStore,
)
from visionguard_edge.logging import configure_logging
from visionguard_edge.metrics_outbox import (
    MetricsOutbox,
    MetricsOutboxError,
    QueuedMetric,
    default_metrics_outbox_path,
)
from visionguard_edge.runtime import HeartbeatRunner


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="visionguard-edge")
    subparsers = parser.add_subparsers(dest="command", required=True)
    subparsers.add_parser("health", help="Check the local Edge Agent installation")
    subparsers.add_parser("version", help="Print the Edge Agent version")

    pair_parser = subparsers.add_parser("pair", help="Pair this agent with an organization")
    pair_parser.add_argument("--name", default=socket.gethostname(), help="Device display name")
    pair_parser.add_argument(
        "--code-stdin",
        action="store_true",
        help="Read the pairing code from standard input",
    )
    pair_parser.add_argument(
        "--force",
        action="store_true",
        help="Replace an existing local identity after server-side revocation",
    )

    subparsers.add_parser("status", help="Show safe local and cloud device status")
    heartbeat_parser = subparsers.add_parser("heartbeat", help="Send an authenticated heartbeat")
    heartbeat_parser.add_argument("--once", action="store_true", required=True)
    subparsers.add_parser("run", help="Run the heartbeat loop")
    subparsers.add_parser("sync-config", help="Fetch safe camera configuration from the cloud")
    subparsers.add_parser("cameras", help="List safe configured cameras from the local cache")
    simulate_parser = subparsers.add_parser(
        "simulate-event",
        help="Queue and upload a simulated person, intrusion, or crowd event",
    )
    simulate_parser.add_argument("--camera-id", help="Configured camera id")
    simulate_parser.add_argument(
        "--event-type",
        choices=("person", "intrusion", "crowd", "boundary_crossing"),
        default="person",
    )
    simulate_parser.add_argument("--zone-id", help="Configured zone id")
    simulate_parser.add_argument("--confidence", type=float, default=0.9)
    simulate_parser.add_argument("--person-count", type=int)
    simulate_parser.add_argument("--snapshot-path", help="Local JPEG/PNG/WebP snapshot path")
    simulate_parser.add_argument("--clip-path", help="Local MP4 clip path")
    subparsers.add_parser("event-queue", help="List local queued simulated events")
    subparsers.add_parser("flush-events", help="Retry pending simulated event uploads")
    metrics_parser = subparsers.add_parser(
        "simulate-metrics",
        help="Queue and upload simulated anonymous occupancy, entry, or exit metrics",
    )
    metrics_parser.add_argument("--camera-id", help="Configured camera id")
    metrics_parser.add_argument("--zone-id", help="Configured zone id")
    metrics_parser.add_argument(
        "--metric-type",
        choices=("occupancy", "entries", "exits"),
        default="occupancy",
    )
    metrics_parser.add_argument(
        "--start", help="UTC bucket start, for example 2026-07-13T10:00:00Z"
    )
    metrics_parser.add_argument("--count", type=int, default=1)
    metrics_parser.add_argument("--seed", type=int, default=1)
    metrics_parser.add_argument("--bucket-seconds", type=int, default=60)
    metrics_parser.add_argument("--base-value", type=int, default=5)
    subparsers.add_parser("metrics-queue", help="List local queued simulated metrics")
    subparsers.add_parser("flush-metrics", help="Retry pending simulated metrics")
    return parser


def _components(settings: EdgeSettings) -> tuple[IdentityStore, EdgeApiClient, ConfigCacheStore]:
    return (
        IdentityStore(settings.identity_path),
        EdgeApiClient(
            base_url=settings.cloud_api_url,
            timeout_seconds=settings.request_timeout_seconds,
        ),
        ConfigCacheStore(settings.config_cache_path),
    )


def _runner(settings: EdgeSettings, store: IdentityStore, client: EdgeApiClient) -> HeartbeatRunner:
    return HeartbeatRunner(
        client=client,
        store=store,
        max_attempts=settings.retry_max_attempts,
        base_delay_seconds=settings.retry_base_delay_seconds,
        max_delay_seconds=settings.retry_max_delay_seconds,
    )


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()

    if args.command == "version":
        print(__version__)
        return 0

    settings = get_settings()
    configure_logging(settings.log_level)
    store, client, config_cache = _components(settings)
    event_outbox_path = settings.outbox_path or default_outbox_path()
    metrics_outbox_path = settings.metrics_outbox_path or default_metrics_outbox_path()

    try:
        if args.command == "health":
            _print_json(
                {
                    "status": "ok",
                    "service": "visionguard-edge",
                    "version": __version__,
                    "paired": store.exists(),
                    "cloud_api_url": settings.cloud_api_url,
                    "config_cache_path": str(config_cache.path),
                    "event_outbox_path": str(event_outbox_path),
                    "metrics_outbox_path": str(metrics_outbox_path),
                }
            )
            return 0

        if args.command == "pair":
            if store.exists() and not args.force:
                raise AlreadyPairedError(
                    "This Edge Agent is already paired. Revoke it first or use --force."
                )
            pairing_code = (
                sys.stdin.readline().strip()
                if args.code_stdin
                else getpass.getpass("Pairing code: ").strip()
            )
            if not pairing_code:
                raise IdentityError("A pairing code is required.")
            pairing_result = client.pair(
                pairing_code=pairing_code,
                display_name=args.name,
                agent_version=__version__,
                platform=sys.platform,
                hostname=socket.gethostname(),
            )
            identity = DeviceIdentity(
                device_id=pairing_result.device_id,
                credential=SecretStr(pairing_result.credential),
                heartbeat_interval_seconds=pairing_result.heartbeat_interval_seconds,
            )
            store.save(identity, force=args.force)
            _print_json({"status": "paired", "device_id": identity.device_id})
            return 0

        identity = store.load()
        if args.command == "status":
            device = client.me(identity)
            _print_json(
                {
                    "paired": True,
                    "device_id": identity.device_id,
                    "status": device.get("status", "unknown"),
                    "display_name": device.get("display_name"),
                    "last_heartbeat_at": device.get("last_heartbeat_at"),
                }
            )
            return 0

        if args.command == "sync-config":
            cached = config_cache.load()
            since_version = cached.config_revision if cached is not None else None
            config_result = client.fetch_config(identity, since_version=since_version)
            if config_result.unchanged and cached is not None:
                _print_json(
                    {
                        "status": "unchanged",
                        "config_revision": cached.config_revision,
                        "camera_count": len(cached.cameras),
                    }
                )
                return 0
            saved = config_cache.save(
                ConfigCacheStore.from_cloud_payload(config_result.model_dump(mode="json"))
            )
            _print_json(
                {
                    "status": "updated" if saved else "unchanged",
                    "config_revision": config_result.config_revision,
                    "camera_count": len(config_result.cameras),
                }
            )
            return 0

        if args.command == "cameras":
            cached = config_cache.load()
            cameras = [] if cached is None else cached.cameras
            _print_json(
                {
                    "config_revision": None if cached is None else cached.config_revision,
                    "cameras": [
                        {
                            "id": camera.id,
                            "name": camera.name,
                            "location_name": camera.location_name,
                            "status": camera.status,
                            "zone_count": len(camera.zones),
                        }
                        for camera in cameras
                    ],
                }
            )
            return 0

        if args.command == "simulate-event":
            event_outbox = EventOutbox(event_outbox_path)
            cached = _require_config(config_cache)
            camera_id = _resolve_camera_id(cached, args.camera_id)
            payload = _simulated_event_payload(
                camera_id=camera_id,
                event_type=args.event_type,
                confidence=args.confidence,
                zone_id=args.zone_id,
                person_count=args.person_count,
            )
            event_outbox.enqueue(
                edge_event_id=str(payload["edge_event_id"]),
                payload=payload,
                snapshot_path=args.snapshot_path,
                clip_path=args.clip_path,
            )
            result = _flush_event_outbox(
                identity=identity,
                client=client,
                outbox=event_outbox,
            )
            _print_json({"queued": event_outbox.count_pending(), **result})
            return 0

        if args.command == "event-queue":
            event_outbox = EventOutbox(event_outbox_path)
            _print_json(
                {
                    "pending_count": event_outbox.count_pending(),
                    "events": [_queued_event_summary(event) for event in event_outbox.list_all()],
                }
            )
            return 0

        if args.command == "flush-events":
            event_outbox = EventOutbox(event_outbox_path)
            result = _flush_event_outbox(
                identity=identity,
                client=client,
                outbox=event_outbox,
            )
            _print_json({"queued": event_outbox.count_pending(), **result})
            return 0

        if args.command == "simulate-metrics":
            metrics_outbox = MetricsOutbox(metrics_outbox_path)
            cached = _require_config(config_cache)
            camera_id = _resolve_camera_id(cached, args.camera_id)
            queued = 0
            for payload in _simulated_metric_payloads(
                camera_id=camera_id,
                zone_id=args.zone_id,
                metric_type=args.metric_type,
                start=args.start,
                count=args.count,
                seed=args.seed,
                bucket_seconds=args.bucket_seconds,
                base_value=args.base_value,
            ):
                if metrics_outbox.enqueue(
                    idempotency_key=str(payload["idempotency_key"]),
                    payload=payload,
                ):
                    queued += 1
            result = _flush_metrics_outbox(
                identity=identity,
                client=client,
                outbox=metrics_outbox,
            )
            _print_json(
                {
                    "simulated": True,
                    "queued_new": queued,
                    "queued": metrics_outbox.count_pending(),
                    **result,
                }
            )
            return 0

        if args.command == "metrics-queue":
            metrics_outbox = MetricsOutbox(metrics_outbox_path)
            _print_json(
                {
                    "pending_count": metrics_outbox.count_pending(),
                    "metrics": [
                        _queued_metric_summary(metric) for metric in metrics_outbox.list_all()
                    ],
                }
            )
            return 0

        if args.command == "flush-metrics":
            metrics_outbox = MetricsOutbox(metrics_outbox_path)
            result = _flush_metrics_outbox(
                identity=identity,
                client=client,
                outbox=metrics_outbox,
            )
            _print_json({"queued": metrics_outbox.count_pending(), **result})
            return 0

        runner = _runner(settings, store, client)
        if args.command == "heartbeat":
            heartbeat_result = runner.heartbeat_once(identity)
            _print_json(
                {
                    "status": heartbeat_result.status,
                    "acknowledged_at": heartbeat_result.acknowledged_at,
                    "next_heartbeat_interval_seconds": (
                        heartbeat_result.next_heartbeat_interval_seconds
                    ),
                }
            )
            return 0

        if args.command == "run":
            try:
                runner.run(identity)
            except KeyboardInterrupt:
                _print_json({"status": "stopped"})
                return 0
    except EdgeAuthenticationError as exc:
        _print_error(str(exc))
        return 3
    except (
        ConfigCacheError,
        EdgeClientError,
        EventOutboxError,
        IdentityError,
        MetricsOutboxError,
    ) as exc:
        _print_error(str(exc))
        return 2

    parser.print_help()
    return 1


def _print_json(payload: dict[str, object]) -> None:
    print(json.dumps(payload, separators=(",", ":")))


def _print_error(message: str) -> None:
    print(json.dumps({"error": message}, separators=(",", ":")), file=sys.stderr)


def _require_config(config_cache: ConfigCacheStore) -> EdgeConfigCache:
    cached = config_cache.load()
    if cached is None or not cached.cameras:
        raise ConfigCacheError("No camera configuration is cached. Run sync-config first.")
    return cached


def _resolve_camera_id(cached: EdgeConfigCache, camera_id: str | None) -> str:
    if camera_id is not None:
        allowed_ids = {camera.id for camera in cached.cameras}
        if camera_id not in allowed_ids:
            raise ConfigCacheError("The camera id is not in the cached Edge configuration.")
        return camera_id
    return cached.cameras[0].id


def _simulated_event_payload(
    *,
    camera_id: str,
    event_type: str,
    confidence: float,
    zone_id: str | None,
    person_count: int | None,
) -> dict[str, Any]:
    occurred_at = datetime.now(UTC).isoformat().replace("+00:00", "Z")
    return {
        "edge_event_id": f"sim-{uuid.uuid4()}",
        "camera_id": camera_id,
        "zone_id": zone_id,
        "event_type": event_type,
        "confidence": confidence,
        "occurred_at": occurred_at,
        "edge_detected_at": occurred_at,
        "person_count": person_count,
        "metadata": {
            "simulated": True,
            "source": "edge_simulator",
            "detection_boxes": [
                {
                    "x": 0.35,
                    "y": 0.2,
                    "width": 0.2,
                    "height": 0.45,
                    "confidence": confidence,
                }
            ],
        },
    }


def _simulated_metric_payloads(
    *,
    camera_id: str,
    zone_id: str | None,
    metric_type: str,
    start: str | None,
    count: int,
    seed: int,
    bucket_seconds: int,
    base_value: int,
) -> list[dict[str, Any]]:
    if count < 1 or count > 500:
        raise ConfigCacheError("Metric simulation count must be between 1 and 500.")
    if bucket_seconds <= 0:
        raise ConfigCacheError("Metric bucket seconds must be positive.")
    if start is None:
        now = datetime.now(UTC)
        aligned = int(now.timestamp()) - (int(now.timestamp()) % bucket_seconds)
        start_at = datetime.fromtimestamp(aligned, UTC)
    else:
        start_at = datetime.fromisoformat(start.replace("Z", "+00:00")).astimezone(UTC)
    payloads: list[dict[str, Any]] = []
    for index in range(count):
        bucket_start = start_at.timestamp() + (index * bucket_seconds)
        value = max(0, base_value + ((seed + index) % 5))
        bucket_iso = datetime.fromtimestamp(bucket_start, UTC).isoformat().replace("+00:00", "Z")
        idempotency_key = (
            f"sim-metric:{camera_id}:{zone_id or 'none'}:{metric_type}:{int(bucket_start)}"
        )
        payload: dict[str, Any] = {
            "idempotency_key": idempotency_key,
            "camera_id": camera_id,
            "zone_id": zone_id,
            "metric_type": metric_type,
            "bucket_start": bucket_iso,
            "bucket_seconds": bucket_seconds,
            "value": value,
            "sample_count": 1 if metric_type != "occupancy" else max(1, bucket_seconds // 5),
        }
        if metric_type == "occupancy":
            payload["minimum_value"] = max(0, value - 2)
            payload["maximum_value"] = value + 2
            payload["last_value"] = value
        payloads.append(payload)
    return payloads


def _flush_event_outbox(
    *,
    identity: DeviceIdentity,
    client: EdgeApiClient,
    outbox: EventOutbox,
) -> dict[str, int]:
    sent = 0
    failed = 0
    for queued_event in outbox.pending():
        try:
            _send_queued_event(identity=identity, client=client, queued_event=queued_event)
        except EdgeTemporaryError as exc:
            outbox.mark_failed(queued_event.edge_event_id, str(exc))
            failed += 1
            continue
        except EdgeClientError as exc:
            outbox.mark_failed(queued_event.edge_event_id, str(exc))
            failed += 1
            continue
        outbox.mark_sent(queued_event.edge_event_id)
        sent += 1
    return {"sent": sent, "failed": failed}


def _flush_metrics_outbox(
    *,
    identity: DeviceIdentity,
    client: EdgeApiClient,
    outbox: MetricsOutbox,
) -> dict[str, int]:
    queued = outbox.pending()
    if not queued:
        return {"sent": 0, "failed": 0, "duplicates": 0}
    try:
        result = client.submit_metrics(
            identity,
            metrics=[metric.payload for metric in queued],
        )
    except EdgeTemporaryError as exc:
        for metric in queued:
            outbox.mark_failed(metric.idempotency_key, str(exc))
        return {"sent": 0, "failed": len(queued), "duplicates": 0}
    except EdgeClientError as exc:
        for metric in queued:
            outbox.mark_failed(metric.idempotency_key, str(exc))
        return {"sent": 0, "failed": len(queued), "duplicates": 0}

    sent = 0
    failed = 0
    duplicates = 0
    by_key = {str(item.get("idempotency_key")): item for item in result.results}
    for metric in queued:
        item = by_key.get(metric.idempotency_key)
        status = None if item is None else item.get("status")
        if status in {"accepted", "duplicate"}:
            outbox.mark_sent(metric.idempotency_key)
            sent += 1
            if status == "duplicate":
                duplicates += 1
        else:
            code = "metric_rejected" if item is None else str(item.get("code") or "metric_rejected")
            outbox.mark_failed(metric.idempotency_key, code)
            failed += 1
    return {"sent": sent, "failed": failed, "duplicates": duplicates}


def _send_queued_event(
    *,
    identity: DeviceIdentity,
    client: EdgeApiClient,
    queued_event: QueuedEvent,
) -> None:
    ingestion = client.ingest_event(identity, payload=queued_event.payload)
    event_id = str(ingestion.event["id"])
    if queued_event.snapshot_path:
        _upload_media(
            identity=identity,
            client=client,
            event_id=event_id,
            media_type="snapshot",
            path=Path(queued_event.snapshot_path),
        )
    if queued_event.clip_path:
        _upload_media(
            identity=identity,
            client=client,
            event_id=event_id,
            media_type="clip",
            path=Path(queued_event.clip_path),
        )


def _upload_media(
    *,
    identity: DeviceIdentity,
    client: EdgeApiClient,
    event_id: str,
    media_type: str,
    path: Path,
) -> None:
    if not path.is_file():
        raise EdgeClientError("Event media file was not found.")
    content_type = _content_type(media_type=media_type, path=path)
    upload = client.create_media_upload(
        identity,
        event_id=event_id,
        media_type=media_type,
        content_type=content_type,
        expected_size_bytes=path.stat().st_size,
    )
    client.upload_media_file(
        upload_url=upload.upload_url,
        file_path=str(path),
        content_type=content_type,
    )
    client.complete_media_upload(identity, event_id=event_id, media_id=upload.id)


def _content_type(*, media_type: str, path: Path) -> str:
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


def _queued_event_summary(event: QueuedEvent) -> dict[str, object]:
    return {
        "edge_event_id": event.edge_event_id,
        "event_type": event.payload.get("event_type"),
        "camera_id": event.payload.get("camera_id"),
        "status": event.status,
        "attempts": event.attempts,
        "last_error": event.last_error,
    }


def _queued_metric_summary(metric: QueuedMetric) -> dict[str, object]:
    return {
        "idempotency_key": metric.idempotency_key,
        "metric_type": metric.payload.get("metric_type"),
        "camera_id": metric.payload.get("camera_id"),
        "zone_id": metric.payload.get("zone_id"),
        "bucket_start": metric.payload.get("bucket_start"),
        "status": metric.status,
        "attempts": metric.attempts,
        "last_error": metric.last_error,
    }
