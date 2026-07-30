from __future__ import annotations

import os
import shutil
from pathlib import Path


class RecordingPathError(ValueError):
    pass


def prepare_recording_root(root: Path) -> Path:
    expanded = root.expanduser()
    resolved = expanded.resolve(strict=False)
    anchor = Path(resolved.anchor).resolve(strict=False)
    home = Path.home().resolve(strict=False)
    if resolved == anchor or resolved == home:
        raise RecordingPathError("Recording root must be a dedicated application directory.")
    resolved.mkdir(parents=True, exist_ok=True)
    _restrict(resolved, 0o700)
    return resolved


def safe_path(root: Path, relative_locator: str) -> Path:
    relative = Path(relative_locator)
    if relative.is_absolute() or ".." in relative.parts or not relative.parts:
        raise RecordingPathError("Recording locator is not a safe relative path.")
    root_resolved = root.resolve(strict=True)
    candidate = root_resolved.joinpath(relative)
    resolved_parent = candidate.parent.resolve(strict=False)
    if not resolved_parent.is_relative_to(root_resolved):
        raise RecordingPathError("Recording locator escapes the recording root.")
    cursor = root_resolved
    for part in relative.parts[:-1]:
        cursor = cursor / part
        if cursor.exists() and cursor.is_symlink():
            raise RecordingPathError("Recording locator traverses a symbolic link.")
    if candidate.exists() and candidate.is_symlink():
        raise RecordingPathError("Recording locator resolves to a symbolic link.")
    return candidate


def make_parent(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    _restrict(path.parent, 0o700)


def available_storage_bytes(root: Path) -> tuple[int, int]:
    usage = shutil.disk_usage(root)
    return usage.free, usage.total


def restrict_file(path: Path) -> None:
    _restrict(path, 0o600)


def _restrict(path: Path, mode: int) -> None:
    try:
        os.chmod(path, mode)
    except OSError:
        # Windows access is inherited from the per-user application directory.
        pass
