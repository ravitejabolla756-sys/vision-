from __future__ import annotations

import base64
import json
import os
import tempfile
import time
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol
from urllib.parse import urlparse

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from pydantic import BaseModel, ConfigDict, Field, SecretStr


class CredentialStoreError(RuntimeError):
    pass


class CredentialConfigurationError(CredentialStoreError):
    pass


class CredentialNotFoundError(CredentialStoreError):
    pass


class CredentialTamperError(CredentialStoreError):
    pass


ALLOWED_SCHEMES = {"rtsp", "rtsps"}
ALLOWED_TRANSPORTS = {"tcp", "udp"}
ENVELOPE_VERSION = 1


class CameraCredentialInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    camera_id: uuid.UUID
    scheme: str
    host: str
    port: int | None = Field(default=None, ge=1, le=65535)
    path: str = Field(default="/")
    username: SecretStr | None = None
    password: SecretStr | None = None
    transport: str = "tcp"


class CameraCredentialSecret(BaseModel):
    model_config = ConfigDict(extra="forbid")

    camera_id: uuid.UUID
    scheme: str
    host: str
    port: int | None
    path: str
    username: SecretStr | None
    password: SecretStr | None
    transport: str
    version: int
    updated_at: float


class CameraCredentialStatus(BaseModel):
    model_config = ConfigDict(extra="forbid")

    camera_id: uuid.UUID
    configured: bool
    version: int | None
    updated_at: float | None


class EncryptedCredentialRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    camera_id: uuid.UUID
    version: int
    updated_at: float
    algorithm: str
    nonce: str
    ciphertext: str
    key_id: str


class CredentialFile(BaseModel):
    model_config = ConfigDict(extra="forbid")

    version: int
    records: dict[str, EncryptedCredentialRecord] = Field(default_factory=dict)


class MasterKeyProvider(Protocol):
    key_id: str

    def load_key(self) -> bytes: ...


@dataclass(slots=True)
class StaticMasterKeyProvider:
    key: bytes
    key_id: str = "static-test"
    production_allowed: bool = False

    def load_key(self) -> bytes:
        _validate_master_key(self.key)
        if self.production_allowed:
            raise CredentialConfigurationError("Static master keys are not allowed in production.")
        return self.key


@dataclass(slots=True)
class EnvironmentMasterKeyProvider:
    value_b64: str
    environment: str
    key_id: str = "env-v1"

    def load_key(self) -> bytes:
        if self.environment.lower() not in {"development", "test"}:
            raise CredentialConfigurationError(
                "Environment master keys are allowed only for development or test."
            )
        try:
            key = base64.b64decode(self.value_b64, validate=True)
        except ValueError as exc:
            raise CredentialConfigurationError(
                "Credential master key is not valid base64."
            ) from exc
        _validate_master_key(key)
        return key


@dataclass(slots=True)
class FileMasterKeyProvider:
    path: Path
    key_id: str = "file-v1"

    def load_key(self) -> bytes:
        try:
            key = self.path.read_bytes()
        except FileNotFoundError as exc:
            raise CredentialConfigurationError("Credential master-key file is missing.") from exc
        if os.name != "nt":
            mode = self.path.stat().st_mode & 0o777
            if mode & 0o077:
                raise CredentialConfigurationError(
                    "Credential master-key file permissions must not allow group/other access."
                )
        _validate_master_key(key)
        return key


def default_credential_store_path() -> Path:
    if os.name == "nt":
        base = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
        return base / "VisionGuard" / "edge-agent" / "camera-credentials.json"
    base = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
    return base / "visionguard" / "edge-agent" / "camera-credentials.json"


def default_master_key_provider(
    *,
    environment: str,
    master_key_b64: str | None,
    master_key_file: Path | None,
) -> MasterKeyProvider:
    if master_key_b64:
        return EnvironmentMasterKeyProvider(value_b64=master_key_b64, environment=environment)
    if master_key_file is not None:
        return FileMasterKeyProvider(master_key_file)
    raise CredentialConfigurationError(
        "Secure credential master-key material is unavailable. Configure "
        "EDGE_AGENT_CREDENTIAL_MASTER_KEY_FILE for production or "
        "EDGE_AGENT_CREDENTIAL_MASTER_KEY_B64 for development/test."
    )


class CameraCredentialStore:
    def list_status(self) -> list[CameraCredentialStatus]:
        raise NotImplementedError

    def status(self, camera_id: uuid.UUID) -> CameraCredentialStatus:
        raise NotImplementedError

    def set(self, credential: CameraCredentialInput) -> CameraCredentialStatus:
        raise NotImplementedError

    def get(self, camera_id: uuid.UUID) -> CameraCredentialSecret:
        raise NotImplementedError

    def delete(self, camera_id: uuid.UUID) -> bool:
        raise NotImplementedError


class EncryptedFileCameraCredentialStore(CameraCredentialStore):
    def __init__(
        self,
        path: Path | None = None,
        key_provider: MasterKeyProvider | None = None,
    ) -> None:
        self.path = path or default_credential_store_path()
        if key_provider is None:
            raise CredentialConfigurationError("A credential master-key provider is required.")
        self.key_provider = key_provider

    def list_status(self) -> list[CameraCredentialStatus]:
        file = self._load_file()
        return [
            CameraCredentialStatus(
                camera_id=record.camera_id,
                configured=True,
                version=record.version,
                updated_at=record.updated_at,
            )
            for record in sorted(file.records.values(), key=lambda item: str(item.camera_id))
        ]

    def status(self, camera_id: uuid.UUID) -> CameraCredentialStatus:
        file = self._load_file()
        record = file.records.get(str(camera_id))
        return CameraCredentialStatus(
            camera_id=camera_id,
            configured=record is not None,
            version=None if record is None else record.version,
            updated_at=None if record is None else record.updated_at,
        )

    def set(self, credential: CameraCredentialInput) -> CameraCredentialStatus:
        normalized = normalize_credential_input(credential)
        key = self.key_provider.load_key()
        file = self._load_file()
        updated_at = time.time()
        payload = {
            "camera_id": str(normalized.camera_id),
            "scheme": normalized.scheme,
            "host": normalized.host,
            "port": normalized.port,
            "path": normalized.path,
            "username": _secret_value(normalized.username),
            "password": _secret_value(normalized.password),
            "transport": normalized.transport,
            "version": ENVELOPE_VERSION,
            "updated_at": updated_at,
        }
        nonce = os.urandom(12)
        aad = str(normalized.camera_id).encode("utf-8")
        ciphertext = AESGCM(key).encrypt(
            nonce,
            json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8"),
            aad,
        )
        record = EncryptedCredentialRecord(
            camera_id=normalized.camera_id,
            version=ENVELOPE_VERSION,
            updated_at=updated_at,
            algorithm="AES-256-GCM",
            nonce=base64.b64encode(nonce).decode("ascii"),
            ciphertext=base64.b64encode(ciphertext).decode("ascii"),
            key_id=self.key_provider.key_id,
        )
        file.records[str(normalized.camera_id)] = record
        self._save_file(file)
        return self.status(normalized.camera_id)

    def get(self, camera_id: uuid.UUID) -> CameraCredentialSecret:
        file = self._load_file()
        record = file.records.get(str(camera_id))
        if record is None:
            raise CredentialNotFoundError("Local camera credentials are not configured.")
        key = self.key_provider.load_key()
        try:
            plaintext = AESGCM(key).decrypt(
                base64.b64decode(record.nonce, validate=True),
                base64.b64decode(record.ciphertext, validate=True),
                str(camera_id).encode("utf-8"),
            )
        except (InvalidTag, ValueError) as exc:
            raise CredentialTamperError("Local camera credentials failed authentication.") from exc
        try:
            payload = json.loads(plaintext.decode("utf-8"))
            secret = CameraCredentialSecret.model_validate(payload)
        except (ValueError, TypeError) as exc:
            raise CredentialTamperError("Local camera credentials are invalid.") from exc
        return secret

    def delete(self, camera_id: uuid.UUID) -> bool:
        file = self._load_file()
        existed = file.records.pop(str(camera_id), None) is not None
        if existed:
            self._save_file(file)
        return existed

    def _load_file(self) -> CredentialFile:
        try:
            payload = json.loads(self.path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return CredentialFile(version=ENVELOPE_VERSION, records={})
        except (OSError, ValueError) as exc:
            raise CredentialStoreError("The local camera credential store is invalid.") from exc
        try:
            return CredentialFile.model_validate(payload)
        except ValueError as exc:
            raise CredentialStoreError("The local camera credential store is invalid.") from exc

    def _save_file(self, file: CredentialFile) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        _restrict_permissions(self.path.parent, 0o700)
        payload = json.dumps(file.model_dump(mode="json"), separators=(",", ":"), sort_keys=True)
        temporary_path: Path | None = None
        try:
            descriptor, raw_path = tempfile.mkstemp(
                prefix=f".{self.path.name}.",
                suffix=".tmp",
                dir=self.path.parent,
            )
            temporary_path = Path(raw_path)
            with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
                handle.write(payload)
                handle.flush()
                os.fsync(handle.fileno())
            _restrict_permissions(temporary_path, 0o600)
            os.replace(temporary_path, self.path)
            _restrict_permissions(self.path, 0o600)
        finally:
            if temporary_path is not None and temporary_path.exists():
                temporary_path.unlink()


class InMemoryCameraCredentialStore(CameraCredentialStore):
    def __init__(self) -> None:
        self.records: dict[uuid.UUID, CameraCredentialSecret] = {}

    def list_status(self) -> list[CameraCredentialStatus]:
        return [self.status(camera_id) for camera_id in sorted(self.records)]

    def status(self, camera_id: uuid.UUID) -> CameraCredentialStatus:
        record = self.records.get(camera_id)
        return CameraCredentialStatus(
            camera_id=camera_id,
            configured=record is not None,
            version=None if record is None else record.version,
            updated_at=None if record is None else record.updated_at,
        )

    def set(self, credential: CameraCredentialInput) -> CameraCredentialStatus:
        normalized = normalize_credential_input(credential)
        self.records[normalized.camera_id] = CameraCredentialSecret(
            camera_id=normalized.camera_id,
            scheme=normalized.scheme,
            host=normalized.host,
            port=normalized.port,
            path=normalized.path,
            username=normalized.username,
            password=normalized.password,
            transport=normalized.transport,
            version=ENVELOPE_VERSION,
            updated_at=time.time(),
        )
        return self.status(normalized.camera_id)

    def get(self, camera_id: uuid.UUID) -> CameraCredentialSecret:
        try:
            return self.records[camera_id]
        except KeyError as exc:
            raise CredentialNotFoundError("Local camera credentials are not configured.") from exc

    def delete(self, camera_id: uuid.UUID) -> bool:
        return self.records.pop(camera_id, None) is not None


def credential_from_url(
    *,
    camera_id: uuid.UUID,
    url: str,
    username: str | None,
    password: str | None,
    transport: str,
) -> CameraCredentialInput:
    parsed = urlparse(url)
    if parsed.username or parsed.password:
        raise CredentialConfigurationError(
            "Embedded RTSP credentials are rejected. Provide username/password separately."
        )
    if parsed.scheme not in ALLOWED_SCHEMES:
        raise CredentialConfigurationError("Only rtsp:// and rtsps:// camera URLs are supported.")
    if not parsed.hostname:
        raise CredentialConfigurationError("Camera host is required.")
    return normalize_credential_input(
        CameraCredentialInput(
            camera_id=camera_id,
            scheme=parsed.scheme,
            host=parsed.hostname,
            port=parsed.port,
            path=parsed.path or "/",
            username=None if username is None else SecretStr(username),
            password=None if password is None else SecretStr(password),
            transport=transport,
        )
    )


def normalize_credential_input(value: CameraCredentialInput) -> CameraCredentialInput:
    scheme = value.scheme.lower()
    transport = value.transport.lower()
    if scheme not in ALLOWED_SCHEMES:
        raise CredentialConfigurationError("Only rtsp:// and rtsps:// camera URLs are supported.")
    if transport not in ALLOWED_TRANSPORTS:
        raise CredentialConfigurationError("RTSP transport must be tcp or udp.")
    if not value.host or any(character.isspace() for character in value.host):
        raise CredentialConfigurationError("Camera host is invalid.")
    path = value.path or "/"
    if not path.startswith("/"):
        path = f"/{path}"
    if any(character in path for character in ("\r", "\n", "\x00")):
        raise CredentialConfigurationError("Camera path is invalid.")
    return CameraCredentialInput(
        camera_id=value.camera_id,
        scheme=scheme,
        host=value.host,
        port=value.port,
        path=path,
        username=value.username,
        password=value.password,
        transport=transport,
    )


def _secret_value(value: SecretStr | None) -> str | None:
    return None if value is None else value.get_secret_value()


def _validate_master_key(key: bytes) -> None:
    if len(key) != 32:
        raise CredentialConfigurationError("Credential master key must be exactly 32 bytes.")


def _restrict_permissions(path: Path, mode: int) -> None:
    try:
        path.chmod(mode)
    except OSError:
        pass
