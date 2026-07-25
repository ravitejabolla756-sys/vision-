from __future__ import annotations

import base64
import json
import os
import uuid
from pathlib import Path

import pytest
from pydantic import SecretStr

from visionguard_edge.credentials import (
    CameraCredentialInput,
    CredentialConfigurationError,
    CredentialNotFoundError,
    CredentialTamperError,
    EncryptedFileCameraCredentialStore,
    EnvironmentMasterKeyProvider,
    StaticMasterKeyProvider,
    credential_from_url,
)


def _key(value: int = 1) -> bytes:
    return bytes([value]) * 32


def _input(camera_id: uuid.UUID) -> CameraCredentialInput:
    return CameraCredentialInput(
        camera_id=camera_id,
        scheme="rtsp",
        host="camera.local",
        port=554,
        path="/stream",
        username=SecretStr("operator"),
        password=SecretStr("private-password"),
        transport="tcp",
    )


def test_encrypted_store_round_trip_without_plaintext_and_restrictive_permissions(
    tmp_path: Path,
) -> None:
    camera_id = uuid.uuid4()
    store = EncryptedFileCameraCredentialStore(
        tmp_path / "credentials.json",
        StaticMasterKeyProvider(_key()),
    )

    status = store.set(_input(camera_id))
    loaded = store.get(camera_id)

    raw = store.path.read_text(encoding="utf-8")
    assert status.configured is True
    assert loaded.host == "camera.local"
    assert loaded.username is not None
    assert loaded.username.get_secret_value() == "operator"
    assert "camera.local" not in raw
    assert "operator" not in raw
    assert "private-password" not in raw
    if os.name != "nt":
        assert store.path.stat().st_mode & 0o777 == 0o600


def test_same_plaintext_uses_different_nonce_and_ciphertext(tmp_path: Path) -> None:
    camera_id = uuid.uuid4()
    path = tmp_path / "credentials.json"
    store = EncryptedFileCameraCredentialStore(path, StaticMasterKeyProvider(_key()))

    store.set(_input(camera_id))
    first = json.loads(path.read_text(encoding="utf-8"))["records"][str(camera_id)]
    store.set(_input(camera_id))
    second = json.loads(path.read_text(encoding="utf-8"))["records"][str(camera_id)]

    assert first["nonce"] != second["nonce"]
    assert first["ciphertext"] != second["ciphertext"]


def test_tampered_ciphertext_and_wrong_key_fail_closed(tmp_path: Path) -> None:
    camera_id = uuid.uuid4()
    path = tmp_path / "credentials.json"
    store = EncryptedFileCameraCredentialStore(path, StaticMasterKeyProvider(_key()))
    store.set(_input(camera_id))
    payload = json.loads(path.read_text(encoding="utf-8"))
    record = payload["records"][str(camera_id)]
    record["ciphertext"] = base64.b64encode(b"tampered").decode("ascii")
    path.write_text(json.dumps(payload), encoding="utf-8")

    with pytest.raises(CredentialTamperError):
        store.get(camera_id)

    store.set(_input(camera_id))
    wrong_key = EncryptedFileCameraCredentialStore(path, StaticMasterKeyProvider(_key(2)))
    with pytest.raises(CredentialTamperError):
        wrong_key.get(camera_id)


def test_missing_credentials_and_production_env_key_fail_closed(tmp_path: Path) -> None:
    store = EncryptedFileCameraCredentialStore(
        tmp_path / "credentials.json",
        StaticMasterKeyProvider(_key()),
    )

    with pytest.raises(CredentialNotFoundError):
        store.get(uuid.uuid4())

    provider = EnvironmentMasterKeyProvider(
        value_b64=base64.b64encode(_key()).decode("ascii"),
        environment="production",
    )
    with pytest.raises(CredentialConfigurationError):
        provider.load_key()


def test_url_validation_rejects_userinfo_and_bad_scheme() -> None:
    camera_id = uuid.uuid4()

    with pytest.raises(CredentialConfigurationError):
        credential_from_url(
            camera_id=camera_id,
            url="rtsp://user:secret@camera.local/stream",
            username=None,
            password=None,
            transport="tcp",
        )
    with pytest.raises(CredentialConfigurationError):
        credential_from_url(
            camera_id=camera_id,
            url="http://camera.local/stream",
            username=None,
            password=None,
            transport="tcp",
        )
