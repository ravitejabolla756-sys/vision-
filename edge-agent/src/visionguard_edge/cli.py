from __future__ import annotations

import argparse
import getpass
import json
import os
import socket
import sys
import uuid
from dataclasses import asdict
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
from visionguard_edge.counting_evaluation import (
    CountingEvaluationError,
    run_counting_video_evaluation,
)
from visionguard_edge.credentials import (
    CameraCredentialStatus,
    CredentialConfigurationError,
    CredentialNotFoundError,
    CredentialStoreError,
    EncryptedFileCameraCredentialStore,
    credential_from_url,
    default_credential_store_path,
    default_master_key_provider,
)
from visionguard_edge.delivery import EventDeliveryService, content_type_for
from visionguard_edge.demo import (
    DemoManifestError,
    demo_event_payload,
    load_approved_demo_manifest,
)
from visionguard_edge.detection.contracts import DetectorError
from visionguard_edge.detectors.factory import select_object_detector
from visionguard_edge.evaluation.runner import EvaluationError, run_offline_evaluation
from visionguard_edge.event_outbox import (
    EventOutbox,
    EventOutboxError,
    QueuedEvent,
    default_outbox_path,
)
from visionguard_edge.hardware import hardware_profile, hardware_profiles
from visionguard_edge.identity import (
    AlreadyPairedError,
    DeviceIdentity,
    IdentityError,
    IdentityStore,
)
from visionguard_edge.local_analyzer import LocalAnalyzerServerError, run_local_analyzer
from visionguard_edge.local_analyzer_engine import LocalAnalyzerConfigurationError
from visionguard_edge.local_control import LocalControlServer
from visionguard_edge.logging import configure_logging
from visionguard_edge.metrics_outbox import (
    MetricsOutbox,
    MetricsOutboxError,
    QueuedMetric,
    default_metrics_outbox_path,
)
from visionguard_edge.nvidia_capabilities import detect_nvidia_capabilities
from visionguard_edge.openvino_capabilities import detect_openvino_capabilities
from visionguard_edge.recording.catalog import RecordingCatalogue
from visionguard_edge.recording.retention import RecordingRetention
from visionguard_edge.recording.storage import available_storage_bytes, prepare_recording_root
from visionguard_edge.rtsp import FFmpegStreamReader, StreamReaderError, ffmpeg_available
from visionguard_edge.runtime import HeartbeatRunner
from visionguard_edge.runtime_factory import (
    ProductionRuntimeConfigurationError,
    build_production_runtime,
)
from visionguard_edge.soak import SoakConfigurationError, SoakOptions, run_soak_test
from visionguard_edge.streams import build_default_stream_manager


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="visionguard-edge")
    subparsers = parser.add_subparsers(dest="command", required=True)
    subparsers.add_parser("health", help="Check the local Edge Agent installation")
    subparsers.add_parser("version", help="Print the Edge Agent version")
    subparsers.add_parser("hardware-profiles", help="List approved local runtime hardware profiles")
    serve_parser = subparsers.add_parser(
        "serve", help="Run the production multi-camera Edge supervisor"
    )
    serve_parser.add_argument(
        "--duration-seconds", type=float, help="Optional bounded run duration"
    )
    soak_parser = subparsers.add_parser(
        "soak-test", help="Run an opt-in real-camera multi-stream soak test"
    )
    soak_parser.add_argument("--camera-count", type=int, choices=(1, 4, 8), required=True)
    soak_parser.add_argument("--duration-seconds", type=float, required=True)
    soak_parser.add_argument("--output", type=Path, required=True)
    soak_parser.add_argument(
        "--confirm-opt-in", action="store_true", help="Confirm use of configured local cameras"
    )
    analyzer_parser = subparsers.add_parser(
        "local-analyzer",
        help="Run the standalone loopback-only selected-provider video analyzer",
    )
    analyzer_parser.add_argument("--host", default="127.0.0.1")
    analyzer_parser.add_argument("--port", type=int, default=8766)
    analyzer_parser.add_argument(
        "--allowed-origin",
        action="append",
        default=[],
        help="Exact browser origin; repeat to allow more than one local origin",
    )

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
    subparsers.add_parser(
        "recording-status",
        help="Show safe local rolling-recording catalogue and storage status",
    )
    retention_parser = subparsers.add_parser(
        "recording-retention",
        help="Inspect bounded retention decisions without deleting media",
    )
    retention_parser.add_argument("--dry-run", action="store_true", required=True)
    heartbeat_parser = subparsers.add_parser("heartbeat", help="Send an authenticated heartbeat")
    heartbeat_parser.add_argument("--once", action="store_true", required=True)
    subparsers.add_parser("run", help="Run the heartbeat loop")
    subparsers.add_parser("sync-config", help="Fetch safe camera configuration from the cloud")
    subparsers.add_parser("cameras", help="List safe configured cameras from the local cache")
    credentials_parser = subparsers.add_parser(
        "camera-credentials",
        help="Manage local encrypted camera credentials",
    )
    credential_subparsers = credentials_parser.add_subparsers(
        dest="credential_command",
        required=True,
    )
    credential_set = credential_subparsers.add_parser("set", help="Set local RTSP credentials")
    credential_set.add_argument("--camera-id", required=True)
    credential_set.add_argument("--url", required=True, help="RTSP URL without embedded userinfo")
    credential_set.add_argument("--username-env", help="Environment variable containing username")
    credential_set.add_argument("--password-env", help="Environment variable containing password")
    credential_set.add_argument("--username-file", help="File containing username")
    credential_set.add_argument("--password-file", help="File containing password")
    credential_set.add_argument("--transport", choices=("tcp", "udp"), default=None)
    credential_status = credential_subparsers.add_parser("status", help="Show safe status")
    credential_status.add_argument("--camera-id", required=True)
    credential_delete = credential_subparsers.add_parser("delete", help="Delete local credentials")
    credential_delete.add_argument("--camera-id", required=True)
    credential_delete.add_argument("--yes", action="store_true", help="Confirm noninteractively")
    credential_subparsers.add_parser("list", help="List safe credential statuses")
    camera_test_parser = subparsers.add_parser("camera-test", help="Probe a camera stream safely")
    camera_test_parser.add_argument("--camera-id", required=True)
    stream_parser = subparsers.add_parser(
        "streams",
        help="Reconcile streams and submit health once",
    )
    stream_parser.add_argument(
        "--no-read",
        action="store_true",
        help="Probe/start without reading frames",
    )
    doctor_parser = subparsers.add_parser(
        "doctor", help="Run local Edge Agent diagnostics without secrets"
    )
    doctor_parser.add_argument(
        "--nvidia",
        action="store_true",
        help="Include local NVIDIA, CUDA, TensorRT, DeepStream, and provider diagnostics",
    )
    doctor_parser.add_argument(
        "--openvino",
        action="store_true",
        help="Include local Intel OpenVINO devices and selected-provider diagnostics",
    )
    demo_parser = subparsers.add_parser(
        "run-demo",
        help="Replay annotations from a checksum-approved local Demo video",
    )
    demo_parser.add_argument("--session-id", required=True)
    demo_parser.add_argument("--camera-id", required=True)
    demo_parser.add_argument("--manifest", type=Path, required=True)
    demo_parser.add_argument(
        "--confirm-approved-local-asset",
        action="store_true",
        help="Confirm the asset licence and approval reference have been reviewed",
    )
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
    counting_evaluation = subparsers.add_parser(
        "evaluate-counting",
        help="Run real local detection, tracking, and counting on a video",
    )
    counting_evaluation.add_argument("--video", type=Path, required=True)
    counting_evaluation.add_argument("--output", type=Path, required=True)
    counting_evaluation.add_argument(
        "--provider",
        choices=("onnx_cpu", "openvino"),
        required=True,
    )
    counting_evaluation.add_argument("--device", choices=("CPU", "GPU", "AUTO"), default="CPU")
    counting_evaluation.add_argument("--strict-provider", action="store_true")
    counting_evaluation.add_argument(
        "--profile",
        choices=("standard", "traffic", "distant_people", "indoor", "custom"),
        default="standard",
    )
    counting_evaluation.add_argument("--inference-fps", type=float, default=2.0)
    counting_evaluation.add_argument("--max-frames", type=int)
    _add_evaluation_parser(subparsers)
    return parser


def _add_evaluation_parser(subparsers: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    evaluate_parser = subparsers.add_parser(
        "evaluate",
        help="Run offline Vision OS AI evaluation from local annotations and predictions",
    )
    evaluation_subparsers = evaluate_parser.add_subparsers(
        dest="evaluation_command",
        required=True,
    )
    for command in ("detection", "tracking", "counting", "events", "report"):
        command_parser = evaluation_subparsers.add_parser(
            command,
            help=f"Run {command} evaluation",
        )
        command_parser.add_argument("--video-path", help="Local licensed or approved video path")
        command_parser.add_argument("--annotation-path", required=True)
        command_parser.add_argument("--prediction-path", required=True)
        command_parser.add_argument("--model-path")
        command_parser.add_argument("--model-checksum")
        command_parser.add_argument("--output-directory", required=True)
        command_parser.add_argument("--camera-config-path")
        command_parser.add_argument("--zone-config-path")
        command_parser.add_argument("--line-config-path")
        command_parser.add_argument("--gate-config-path")
        command_parser.add_argument("--previous-result-path")
        command_parser.add_argument("--seed", type=int)
        command_parser.add_argument("--max-frames", type=int)
        command_parser.add_argument("--device")
        command_parser.add_argument("--provider")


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

    if args.command == "hardware-profiles":
        _print_json(
            {
                "profiles": [asdict(profile) for profile in hardware_profiles()],
                "gpu_required": False,
                "batch_inference_default": False,
            }
        )
        return 0

    settings = get_settings()
    configure_logging(settings.log_level)
    if args.command == "local-analyzer":
        origins = set(args.allowed_origin) or {
            "http://localhost:3000",
            "http://127.0.0.1:3000",
        }
        try:
            return run_local_analyzer(
                settings,
                host=args.host,
                port=args.port,
                allowed_origins=origins,
            )
        except (
            LocalAnalyzerConfigurationError,
            LocalAnalyzerServerError,
            DetectorError,
        ) as exc:
            _print_error(str(exc))
            return 2
    if args.command == "evaluate-counting":
        try:
            counting_report = run_counting_video_evaluation(
                settings=settings,
                video_path=args.video,
                output_directory=args.output,
                provider=args.provider,
                device=args.device,
                strict_provider=args.strict_provider,
                profile=args.profile,
                inference_fps=args.inference_fps,
                max_frames=args.max_frames,
            )
        except (CountingEvaluationError, LocalAnalyzerConfigurationError, DetectorError) as exc:
            _print_error(str(exc))
            return 2
        _print_json(
            {
                "status": "complete",
                "selected_provider": counting_report["selected_provider"],
                "artifacts": counting_report["artifacts"],
            }
        )
        return 0

    if args.command in {"recording-status", "recording-retention"}:
        event_path = settings.outbox_path or default_outbox_path()
        catalogue_path = (
            settings.recording_catalogue_path or event_path.parent / "recording-catalogue.sqlite3"
        )
        root = prepare_recording_root(settings.recording_root or event_path.parent / "recordings")
        catalogue = RecordingCatalogue(catalogue_path)
        free_bytes, total_bytes = available_storage_bytes(root)
        if args.command == "recording-status":
            _print_json(
                {
                    "recording_enabled": settings.recording_enabled,
                    "catalogue": catalogue.stats(),
                    "available_storage_bytes": free_bytes,
                    "configured_storage_bytes": total_bytes,
                    "storage_reserve_bytes": settings.recording_storage_reserve_bytes,
                    "storage_reserve_met": (free_bytes >= settings.recording_storage_reserve_bytes),
                }
            )
            return 0
        retention = RecordingRetention(
            root=root,
            catalogue=catalogue,
            reserve_bytes=settings.recording_storage_reserve_bytes,
            batch_size=settings.recording_retention_batch_size,
        )
        _print_json(
            {
                "dry_run": True,
                "decisions": [
                    {
                        "segment_id": item.segment_id,
                        "byte_size": item.byte_size,
                        "reason": item.reason,
                    }
                    for item in retention.apply(dry_run=True)
                ],
            }
        )
        return 0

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
                    "credential_store_path": str(
                        settings.credential_store_path or default_credential_store_path()
                    ),
                }
            )
            return 0

        if args.command == "doctor":
            credential_ready = True
            credential_error = None
            try:
                _credential_store(settings).list_status()
            except CredentialStoreError as exc:
                credential_ready = False
                credential_error = str(exc)
            backend_reachable = False
            if store.exists():
                try:
                    client.me(store.load())
                    backend_reachable = True
                except (EdgeClientError, IdentityError):
                    backend_reachable = False
            report: dict[str, object] = {
                "status": "ok",
                "ffmpeg": ffmpeg_available(settings.ffmpeg_path, settings.ffprobe_path),
                "credential_store": {
                    "ready": credential_ready,
                    "error": credential_error,
                    "path": str(settings.credential_store_path or default_credential_store_path()),
                },
                "identity": {"paired": store.exists(), "path": str(store.path)},
                "config_cache": {
                    "exists": config_cache.exists(),
                    "path": str(config_cache.path),
                },
                "backend": {"reachable": backend_reachable},
            }
            if args.nvidia or args.openvino:
                profile = hardware_profile(settings.hardware_profile)
                selection = select_object_detector(
                    settings,
                    candidate_confidence_floor=max(
                        settings.ai_candidate_confidence_floor,
                        min(
                            settings.ai_confidence_threshold,
                            settings.ai_vehicle_confidence_threshold,
                        ),
                    ),
                    profile_provider_order=profile.provider_priority,
                )
                report["detector_provider"] = selection.status.safe_metadata()
                if args.nvidia:
                    report["nvidia"] = detect_nvidia_capabilities(
                        active_detector_provider=selection.status.active_provider
                    ).safe_payload()
                if args.openvino:
                    report["openvino"] = detect_openvino_capabilities(
                        requested_device=settings.openvino_device,
                        model_path=settings.openvino_model_path or settings.ai_model_path,
                        model_precision=settings.openvino_model_precision,
                        active_detector_provider=selection.status.active_provider,
                        fallback_used=selection.status.fallback_used,
                    ).safe_payload()
            _print_json(report)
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

        if args.command == "camera-credentials":
            _handle_camera_credentials(args, settings)
            return 0

        if args.command == "evaluate":
            _print_json(_handle_evaluation(args))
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

        if args.command == "camera-test":
            credential_store = _credential_store(settings)
            test_camera_id = uuid.UUID(args.camera_id)
            try:
                stored_credential = credential_store.get(test_camera_id)
            except CredentialNotFoundError as exc:
                raise CredentialStoreError("Local camera credentials are not configured.") from exc
            reader = FFmpegStreamReader(
                ffmpeg_path=settings.ffmpeg_path,
                ffprobe_path=settings.ffprobe_path,
                probe_timeout_seconds=settings.rtsp_probe_timeout_seconds,
                read_timeout_seconds=settings.rtsp_read_timeout_seconds,
                sample_fps=settings.rtsp_sample_fps,
            )
            try:
                probe = reader.probe(stored_credential)
            except StreamReaderError as exc:
                _print_json(
                    {"camera_id": str(test_camera_id), "status": "failed", "stage": exc.code}
                )
                return 2
            finally:
                reader.stop()
            _print_json(
                {
                    "camera_id": str(test_camera_id),
                    "status": "ok",
                    "width": probe.width,
                    "height": probe.height,
                    "codec": probe.codec,
                    "pixel_format": probe.pixel_format,
                    "observed_fps": probe.observed_fps,
                }
            )
            return 0

        if args.command in {"serve", "soak-test"}:
            if args.command == "soak-test" and not args.confirm_opt_in:
                raise SoakConfigurationError("Soak tests require --confirm-opt-in.")
            credential_store = _credential_store(settings)
            bundle = build_production_runtime(
                settings=settings,
                identity=identity,
                client=client,
                config_cache=config_cache,
                credential_store=credential_store,
            )
            control_server = None
            if args.command == "serve" and settings.local_control_enabled:
                token = settings.local_control_token
                assert token is not None
                control_server = LocalControlServer(
                    manager=bundle.runtime.manager,
                    credential_store=credential_store,
                    host=settings.local_control_host,
                    port=settings.local_control_port,
                    token=token.get_secret_value(),
                    allowed_origins={
                        item.strip()
                        for item in settings.local_control_allowed_origins.split(",")
                        if item.strip()
                    },
                    tls_cert_file=None
                    if settings.local_control_tls_cert_file is None
                    else str(settings.local_control_tls_cert_file),
                    tls_key_file=None
                    if settings.local_control_tls_key_file is None
                    else str(settings.local_control_tls_key_file),
                )
                control_server.start()
            try:
                if args.command == "serve":
                    if bundle.media_worker is not None:
                        bundle.media_worker.start()
                    snapshot = bundle.runtime.run(duration_seconds=args.duration_seconds)
                    _print_json({"status": "stopped", **asdict(snapshot)})
                else:
                    report = run_soak_test(
                        bundle,
                        SoakOptions(
                            camera_count=args.camera_count,
                            duration_seconds=args.duration_seconds,
                            output_path=args.output,
                        ),
                    )
                    _print_json(report)
            except KeyboardInterrupt:
                bundle.runtime.request_stop()
                bundle.runtime.shutdown()
                _print_json({"status": "stopped"})
            finally:
                if bundle.media_worker is not None:
                    bundle.media_worker.stop(timeout_seconds=settings.shutdown_timeout_seconds)
                if control_server is not None:
                    control_server.stop()
            return 0

        if args.command == "streams":
            credential_store = _credential_store(settings)
            manager = build_default_stream_manager(
                identity=identity,
                client=client,
                config_cache=config_cache,
                credential_store=credential_store,
                ffmpeg_path=settings.ffmpeg_path,
                ffprobe_path=settings.ffprobe_path,
                probe_timeout_seconds=settings.rtsp_probe_timeout_seconds,
                read_timeout_seconds=settings.rtsp_read_timeout_seconds,
                sample_fps=settings.rtsp_sample_fps,
                max_streams=settings.rtsp_max_concurrent_streams,
                backoff_base_seconds=settings.rtsp_backoff_base_seconds,
                backoff_max_seconds=settings.rtsp_backoff_max_seconds,
            )
            try:
                stream_result = manager.reconcile_once(read_frames=not args.no_read)
            finally:
                manager.shutdown()
            _print_json(stream_result)
            return 0

        if args.command == "run-demo":
            if not args.confirm_approved_local_asset:
                raise DemoManifestError("Demo playback requires --confirm-approved-local-asset.")
            _print_json(_run_demo(args=args, identity=identity, client=client))
            return 0

        if args.command == "simulate-event":
            event_outbox = EventOutbox(event_outbox_path)
            cached = _require_config(config_cache)
            simulated_camera_id = _resolve_camera_id(cached, args.camera_id)
            payload = _simulated_event_payload(
                camera_id=simulated_camera_id,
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
            event_flush_result = _flush_event_outbox(
                identity=identity,
                client=client,
                outbox=event_outbox,
            )
            _print_json({"queued": event_outbox.count_pending(), **event_flush_result})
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
            event_flush_result = _flush_event_outbox(
                identity=identity,
                client=client,
                outbox=event_outbox,
            )
            _print_json({"queued": event_outbox.count_pending(), **event_flush_result})
            return 0

        if args.command == "simulate-metrics":
            metrics_outbox = MetricsOutbox(metrics_outbox_path)
            cached = _require_config(config_cache)
            metric_camera_id = _resolve_camera_id(cached, args.camera_id)
            queued = 0
            for payload in _simulated_metric_payloads(
                camera_id=metric_camera_id,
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
            metric_flush_result = _flush_metrics_outbox(
                identity=identity,
                client=client,
                outbox=metrics_outbox,
            )
            _print_json(
                {
                    "simulated": True,
                    "queued_new": queued,
                    "queued": metrics_outbox.count_pending(),
                    **metric_flush_result,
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
            metric_flush_result = _flush_metrics_outbox(
                identity=identity,
                client=client,
                outbox=metrics_outbox,
            )
            _print_json({"queued": metrics_outbox.count_pending(), **metric_flush_result})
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
        CredentialStoreError,
        EdgeClientError,
        EventOutboxError,
        IdentityError,
        MetricsOutboxError,
        EvaluationError,
        DetectorError,
        DemoManifestError,
        ProductionRuntimeConfigurationError,
        SoakConfigurationError,
    ) as exc:
        _print_error(str(exc))
        return 2

    parser.print_help()
    return 1


def _print_json(payload: dict[str, object]) -> None:
    print(json.dumps(payload, separators=(",", ":")))


def _print_error(message: str) -> None:
    print(json.dumps({"error": message}, separators=(",", ":")), file=sys.stderr)


def _handle_evaluation(args: Any) -> dict[str, object]:
    if args.video_path and not Path(args.video_path).is_file():
        raise EvaluationError("Evaluation video path does not exist.")
    for optional_path in (
        args.camera_config_path,
        args.zone_config_path,
        args.line_config_path,
    ):
        if optional_path and not Path(optional_path).is_file():
            raise EvaluationError(f"Evaluation config path does not exist: {optional_path}")
    return run_offline_evaluation(
        task=args.evaluation_command,
        annotation_path=Path(args.annotation_path),
        prediction_path=Path(args.prediction_path),
        output_dir=Path(args.output_directory),
        gate_config_path=None if args.gate_config_path is None else Path(args.gate_config_path),
        previous_result_path=(
            None if args.previous_result_path is None else Path(args.previous_result_path)
        ),
        model_path=None if args.model_path is None else Path(args.model_path),
        model_checksum=args.model_checksum,
        deterministic_seed=args.seed,
        max_frames=args.max_frames,
        runtime_provider=args.provider or args.device,
    )


def _credential_store(settings: EdgeSettings) -> EncryptedFileCameraCredentialStore:
    provider = default_master_key_provider(
        environment=settings.environment,
        master_key_b64=settings.credential_master_key_b64,
        master_key_file=settings.credential_master_key_file,
    )
    return EncryptedFileCameraCredentialStore(
        settings.credential_store_path or default_credential_store_path(),
        provider,
    )


def _handle_camera_credentials(args: Any, settings: EdgeSettings) -> None:
    credential_store = _credential_store(settings)
    if args.credential_command == "list":
        _print_json(
            {
                "credentials": [
                    _credential_status_payload(status) for status in credential_store.list_status()
                ]
            }
        )
        return
    credential_camera_id = uuid.UUID(args.camera_id)
    if args.credential_command == "status":
        _print_json(_credential_status_payload(credential_store.status(credential_camera_id)))
        return
    if args.credential_command == "delete":
        if not args.yes:
            confirmation = input("Delete local camera credentials? Type DELETE: ")
            if confirmation != "DELETE":
                raise CredentialStoreError("Credential deletion was not confirmed.")
        deleted = credential_store.delete(credential_camera_id)
        _print_json({"camera_id": str(credential_camera_id), "deleted": deleted})
        return
    username = _read_secret_input(
        label="RTSP username",
        env_name=args.username_env,
        file_path=args.username_file,
        required=False,
    )
    password = _read_secret_input(
        label="RTSP password",
        env_name=args.password_env,
        file_path=args.password_file,
        required=False,
        hidden=True,
    )
    credential_input = credential_from_url(
        camera_id=credential_camera_id,
        url=args.url,
        username=username,
        password=password,
        transport=args.transport or settings.rtsp_transport,
    )
    status = credential_store.set(credential_input)
    _print_json(_credential_status_payload(status))


def _credential_status_payload(status: CameraCredentialStatus) -> dict[str, object]:
    camera_id = status.camera_id
    return {
        "camera_id": str(camera_id),
        "configured": status.configured,
        "version": status.version,
        "updated_at": status.updated_at,
    }


def _read_secret_input(
    *,
    label: str,
    env_name: str | None,
    file_path: str | None,
    required: bool,
    hidden: bool = False,
) -> str | None:
    if env_name:
        value = os.environ.get(env_name)
        if value is None and required:
            raise CredentialConfigurationError(f"{label} environment variable is missing.")
        return value
    if file_path:
        try:
            return Path(file_path).read_text(encoding="utf-8").strip()
        except OSError as exc:
            raise CredentialConfigurationError(f"{label} file could not be read.") from exc
    prompt = f"{label}: "
    value = getpass.getpass(prompt).strip() if hidden else input(prompt).strip()
    if not value and required:
        raise CredentialConfigurationError(f"{label} is required.")
    return value or None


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
    result = EventDeliveryService(identity=identity, client=client, outbox=outbox).flush()
    return {"sent": result.sent, "failed": result.failed}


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


def _run_demo(
    *,
    args: Any,
    identity: DeviceIdentity,
    client: EdgeApiClient,
) -> dict[str, object]:
    loaded = load_approved_demo_manifest(args.manifest)
    try:
        demo_session_id = uuid.UUID(args.session_id)
        camera_id = uuid.UUID(args.camera_id)
    except ValueError as exc:
        raise DemoManifestError("Demo session and camera ids must be valid UUIDs.") from exc
    started_at = datetime.now(UTC)
    submitted = 0
    for event_index, event in enumerate(loaded.manifest.events):
        payload = demo_event_payload(
            approved_asset_id=loaded.manifest.asset_id,
            demo_session_id=demo_session_id,
            camera_id=camera_id,
            event=event,
            event_index=event_index,
            started_at=started_at,
        )
        ingestion = client.ingest_demo_event(
            identity,
            demo_session_id=str(demo_session_id),
            payload=payload,
        )
        cloud_event_id = str(ingestion.event["id"])
        snapshot = loaded.evidence_path(event.snapshot_path, {".jpg", ".jpeg", ".png", ".webp"})
        clip = loaded.evidence_path(event.clip_path, {".mp4"})
        if snapshot is not None:
            _upload_media(
                identity=identity,
                client=client,
                event_id=cloud_event_id,
                media_type="snapshot",
                path=snapshot,
            )
        if clip is not None:
            _upload_media(
                identity=identity,
                client=client,
                event_id=cloud_event_id,
                media_type="clip",
                path=clip,
            )
        submitted += 1
    return {
        "label": "Demo",
        "asset_id": loaded.manifest.asset_id,
        "session_id": str(demo_session_id),
        "events_submitted": submitted,
        "continuous_video_uploaded": False,
    }


def _content_type(*, media_type: str, path: Path) -> str:
    return content_type_for(media_type=media_type, path=path)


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
