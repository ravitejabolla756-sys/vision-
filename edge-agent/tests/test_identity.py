from __future__ import annotations

import os
from pathlib import Path

import pytest
from pydantic import SecretStr

from visionguard_edge.identity import AlreadyPairedError, DeviceIdentity, IdentityStore


def identity(secret: str = "permanent-device-secret") -> DeviceIdentity:
    return DeviceIdentity(
        device_id="11111111-1111-1111-1111-111111111111",
        credential=SecretStr(secret),
        heartbeat_interval_seconds=30,
    )


def test_identity_is_saved_atomically_and_loaded(tmp_path: Path) -> None:
    path = tmp_path / "config" / "identity.json"
    store = IdentityStore(path)

    store.save(identity())
    loaded = store.load()

    assert loaded.device_id == identity().device_id
    assert loaded.credential.get_secret_value() == "permanent-device-secret"
    assert not list(path.parent.glob("*.tmp"))
    if os.name != "nt":
        assert path.stat().st_mode & 0o777 == 0o600


def test_existing_identity_requires_explicit_force(tmp_path: Path) -> None:
    store = IdentityStore(tmp_path / "identity.json")
    store.save(identity())

    with pytest.raises(AlreadyPairedError):
        store.save(identity("replacement-secret"))

    store.save(identity("replacement-secret"), force=True)
    assert store.load().credential.get_secret_value() == "replacement-secret"


def test_local_identity_paths_are_gitignored() -> None:
    gitignore = (Path(__file__).resolve().parents[2] / ".gitignore").read_text(encoding="utf-8")

    assert ".visionguard-edge/" in gitignore
    assert "edge-agent/identity.json" in gitignore
