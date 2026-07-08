from __future__ import annotations

import argparse

from app.db.commands import reset_database, seed_database


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="visionguard-db")
    subparsers = parser.add_subparsers(dest="command", required=True)

    subparsers.add_parser("seed")

    reset_parser = subparsers.add_parser("reset")
    reset_parser.add_argument("--force", action="store_true")

    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()

    if args.command == "seed":
        seed_database()
        return 0

    if args.command == "reset":
        reset_database(force=args.force)
        return 0

    parser.print_help()
    return 1
