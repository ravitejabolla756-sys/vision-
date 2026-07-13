from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, ValidationError


class ConfigCacheError(RuntimeError):
    pass


class CachedZone(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    name: str
    zone_type: str
    normalized_polygon: list[dict[str, float]]


class CachedCamera(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    name: str
    location_name: str | None = None
    status: str
    zones: list[CachedZone] = Field(default_factory=list)


class EdgeConfigCache(BaseModel):
    model_config = ConfigDict(extra="forbid")

    config_revision: int = Field(ge=0)
    server_time: str
    cameras: list[CachedCamera] = Field(default_factory=list)


def default_config_cache_path() -> Path:
    if os.name == "nt":
        base = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
        return base / "VisionGuard" / "edge-agent" / "config.json"
    base = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
    return base / "visionguard" / "edge-agent" / "config.json"


class ConfigCacheStore:
    def __init__(self, path: Path | None = None) -> None:
        self.path = path or default_config_cache_path()

    def exists(self) -> bool:
        return self.path.is_file()

    def load(self) -> EdgeConfigCache | None:
        try:
            payload = json.loads(self.path.read_text(encoding="utf-8"))
            return EdgeConfigCache.model_validate(payload)
        except FileNotFoundError:
            return None
        except (OSError, ValueError, ValidationError) as exc:
            raise ConfigCacheError("The local Edge configuration cache is invalid.") from exc

    def save(self, cache: EdgeConfigCache) -> bool:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = cache.model_dump(mode="json")
        new_content = json.dumps(payload, separators=(",", ":"), sort_keys=True)
        if self.exists():
            try:
                if self.path.read_text(encoding="utf-8") == new_content:
                    return False
            except OSError:
                pass
        temporary_path: Path | None = None
        try:
            descriptor, raw_path = tempfile.mkstemp(
                prefix=f".{self.path.name}.",
                suffix=".tmp",
                dir=self.path.parent,
            )
            temporary_path = Path(raw_path)
            with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
                handle.write(new_content)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temporary_path, self.path)
            return True
        finally:
            if temporary_path is not None and temporary_path.exists():
                temporary_path.unlink()

    @staticmethod
    def from_cloud_payload(payload: dict[str, Any]) -> EdgeConfigCache:
        return EdgeConfigCache.model_validate(
            {
                "config_revision": payload["config_revision"],
                "server_time": payload["server_time"],
                "cameras": payload.get("cameras", []),
            }
        )
