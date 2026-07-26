from __future__ import annotations

import hashlib
import json
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

DemoEventType = Literal[
    "person",
    "intrusion",
    "crowd",
    "boundary_crossing",
    "loitering",
    "fall",
    "fire",
    "smoke",
    "fight",
    "vehicle_count",
    "vehicle_count_threshold",
    "wrong_direction_candidate",
    "stopped_vehicle_candidate",
    "parking_occupancy",
    "congestion_candidate",
    "restricted_vehicle_candidate",
]


class DemoManifestError(RuntimeError):
    """Raised when an approved local Demo manifest is unsafe or invalid."""


class DemoEvent(BaseModel):
    model_config = ConfigDict(extra="forbid")

    offset_seconds: float = Field(ge=0, le=3600)
    event_type: DemoEventType
    confidence: float = Field(ge=0, le=1)
    person_count: int | None = Field(default=None, ge=0, le=10000)
    vehicle_count: int | None = Field(default=None, ge=0, le=100000)
    detection_pack: str = Field(min_length=1, max_length=80, pattern=r"^[a-z0-9_.-]+$")
    model_version: str | None = Field(default=None, max_length=120)
    snapshot_path: str | None = Field(default=None, max_length=240)
    clip_path: str | None = Field(default=None, max_length=240)


class ApprovedDemoManifest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    version: Literal[1]
    asset_id: str = Field(min_length=1, max_length=120, pattern=r"^[A-Za-z0-9_.-]+$")
    video_path: str = Field(min_length=1, max_length=240)
    video_sha256: str = Field(min_length=64, max_length=64, pattern=r"^[a-fA-F0-9]{64}$")
    license: str = Field(min_length=1, max_length=255)
    approval_reference: str = Field(min_length=1, max_length=255)
    events: list[DemoEvent] = Field(min_length=1, max_length=100)

    @field_validator("events")
    @classmethod
    def chronological(cls, value: list[DemoEvent]) -> list[DemoEvent]:
        offsets = [item.offset_seconds for item in value]
        if offsets != sorted(offsets):
            raise ValueError("Demo events must be chronological")
        return value


@dataclass(frozen=True)
class LoadedDemoManifest:
    manifest: ApprovedDemoManifest
    directory: Path
    video_path: Path

    def evidence_path(self, relative_path: str | None, suffixes: set[str]) -> Path | None:
        if relative_path is None:
            return None
        path = _contained_file(self.directory, relative_path)
        if path.suffix.lower() not in suffixes:
            raise DemoManifestError("Demo evidence has an unsupported file type.")
        return path


def load_approved_demo_manifest(path: Path) -> LoadedDemoManifest:
    manifest_path = path.expanduser().resolve()
    if not manifest_path.is_file():
        raise DemoManifestError("The Demo manifest does not exist.")
    if manifest_path.stat().st_size > 1_000_000:
        raise DemoManifestError("The Demo manifest exceeds the 1 MB limit.")
    try:
        payload = json.loads(manifest_path.read_text(encoding="utf-8"))
        manifest = ApprovedDemoManifest.model_validate(payload)
    except (OSError, ValueError, ValidationError) as exc:
        raise DemoManifestError("The Demo manifest is invalid.") from exc

    directory = manifest_path.parent
    video_path = _contained_file(directory, manifest.video_path)
    if _sha256(video_path) != manifest.video_sha256.lower():
        raise DemoManifestError("The approved Demo video checksum does not match.")
    loaded = LoadedDemoManifest(manifest=manifest, directory=directory, video_path=video_path)
    for event in manifest.events:
        loaded.evidence_path(event.snapshot_path, {".jpg", ".jpeg", ".png", ".webp"})
        loaded.evidence_path(event.clip_path, {".mp4"})
    return loaded


def demo_event_payload(
    *,
    demo_session_id: uuid.UUID,
    camera_id: uuid.UUID,
    approved_asset_id: str,
    event: DemoEvent,
    event_index: int,
    started_at: datetime,
) -> dict[str, object]:
    occurred_at = started_at.astimezone(UTC) + timedelta(seconds=event.offset_seconds)
    return {
        "edge_event_id": f"demo-{demo_session_id}-{event_index}",
        "camera_id": str(camera_id),
        "event_type": event.event_type,
        "confidence": event.confidence,
        "occurred_at": occurred_at.isoformat(),
        "edge_detected_at": occurred_at.isoformat(),
        "person_count": event.person_count,
        "metadata": {
            "simulated": True,
            "source": "approved_demo_video",
            "approved_demo_asset_id": approved_asset_id,
            "detection_pack": event.detection_pack,
            "vehicle_count": event.vehicle_count,
            "model_version": event.model_version,
        },
    }


def _contained_file(directory: Path, relative_path: str) -> Path:
    candidate = (directory / relative_path).resolve()
    try:
        candidate.relative_to(directory)
    except ValueError as exc:
        raise DemoManifestError("Demo assets must remain inside the manifest directory.") from exc
    if not candidate.is_file():
        raise DemoManifestError("A referenced Demo asset does not exist.")
    return candidate


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()
