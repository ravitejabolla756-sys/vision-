from __future__ import annotations

import argparse
import json

from visionguard_edge import __version__
from visionguard_edge.config import get_settings
from visionguard_edge.logging import configure_logging


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="visionguard-edge")
    subparsers = parser.add_subparsers(dest="command", required=True)
    subparsers.add_parser("health")
    subparsers.add_parser("version")
    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    settings = get_settings()
    configure_logging(settings.log_level)

    if args.command == "health":
        print(
            json.dumps(
                {
                    "status": "ok",
                    "service": "visionguard-edge",
                    "version": __version__,
                    "device_id": settings.device_id,
                    "cloud_api_url": settings.cloud_api_url,
                }
            )
        )
        return 0

    if args.command == "version":
        print(__version__)
        return 0

    parser.print_help()
    return 1
