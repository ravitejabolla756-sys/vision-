from __future__ import annotations

import argparse
import getpass
import json
import socket
import sys

from pydantic import SecretStr

from visionguard_edge import __version__
from visionguard_edge.client import (
    EdgeApiClient,
    EdgeAuthenticationError,
    EdgeClientError,
)
from visionguard_edge.config import EdgeSettings, get_settings
from visionguard_edge.identity import (
    AlreadyPairedError,
    DeviceIdentity,
    IdentityError,
    IdentityStore,
)
from visionguard_edge.logging import configure_logging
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
    return parser


def _components(settings: EdgeSettings) -> tuple[IdentityStore, EdgeApiClient]:
    return (
        IdentityStore(settings.identity_path),
        EdgeApiClient(
            base_url=settings.cloud_api_url,
            timeout_seconds=settings.request_timeout_seconds,
        ),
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
    store, client = _components(settings)

    try:
        if args.command == "health":
            _print_json(
                {
                    "status": "ok",
                    "service": "visionguard-edge",
                    "version": __version__,
                    "paired": store.exists(),
                    "cloud_api_url": settings.cloud_api_url,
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
    except (EdgeClientError, IdentityError) as exc:
        _print_error(str(exc))
        return 2

    parser.print_help()
    return 1


def _print_json(payload: dict[str, object]) -> None:
    print(json.dumps(payload, separators=(",", ":")))


def _print_error(message: str) -> None:
    print(json.dumps({"error": message}, separators=(",", ":")), file=sys.stderr)
