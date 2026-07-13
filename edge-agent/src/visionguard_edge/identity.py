from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, SecretStr


class IdentityError(RuntimeError):
    pass


class AlreadyPairedError(IdentityError):
    pass


class DeviceIdentity(BaseModel):
    model_config = ConfigDict(extra="forbid")

    device_id: str
    credential: SecretStr
    heartbeat_interval_seconds: int = Field(ge=10, le=3600)


def default_identity_path() -> Path:
    if os.name == "nt":
        base = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
        return base / "VisionGuard" / "edge-agent" / "identity.json"
    base = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
    return base / "visionguard" / "edge-agent" / "identity.json"


class IdentityStore:
    def __init__(self, path: Path | None = None) -> None:
        self.path = path or default_identity_path()

    def exists(self) -> bool:
        return self.path.is_file()

    def load(self) -> DeviceIdentity:
        try:
            payload = json.loads(self.path.read_text(encoding="utf-8"))
            return DeviceIdentity.model_validate(payload)
        except FileNotFoundError as exc:
            raise IdentityError("This Edge Agent is not paired.") from exc
        except (OSError, ValueError) as exc:
            raise IdentityError("The stored Edge Agent identity is invalid.") from exc

    def save(self, identity: DeviceIdentity, *, force: bool = False) -> None:
        if self.exists() and not force:
            raise AlreadyPairedError(
                "This Edge Agent is already paired. Use --force only after revoking the old device."
            )
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._restrict_permissions(self.path.parent, 0o700)
        payload = identity.model_dump(mode="json")
        payload["credential"] = identity.credential.get_secret_value()

        temporary_path: Path | None = None
        try:
            descriptor, raw_path = tempfile.mkstemp(
                prefix=f".{self.path.name}.",
                suffix=".tmp",
                dir=self.path.parent,
            )
            temporary_path = Path(raw_path)
            with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
                json.dump(payload, handle, separators=(",", ":"))
                handle.flush()
                os.fsync(handle.fileno())
            self._restrict_permissions(temporary_path, 0o600)
            os.replace(temporary_path, self.path)
            self._restrict_permissions(self.path, 0o600)
        finally:
            if temporary_path is not None and temporary_path.exists():
                temporary_path.unlink()

    @staticmethod
    def _restrict_permissions(path: Path, mode: int) -> None:
        try:
            path.chmod(mode)
        except OSError:
            # Windows ACLs are inherited from the user profile directory.
            pass
