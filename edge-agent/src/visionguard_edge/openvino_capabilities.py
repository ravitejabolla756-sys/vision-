from __future__ import annotations

import importlib.util
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True, slots=True)
class OpenVinoCapabilityReport:
    installed: bool
    version: str | None
    available_devices: tuple[str, ...]
    device_names: dict[str, str]
    selected_device: str | None
    gpu_available: bool
    gpu_model: str | None
    model_configured: bool
    model_precision: str | None
    active_detector_provider: str
    fallback_used: bool
    failure_reason: str | None

    def safe_payload(self) -> dict[str, object]:
        return {
            "installed": self.installed,
            "version": self.version,
            "available_devices": list(self.available_devices),
            "device_names": dict(self.device_names),
            "selected_device": self.selected_device,
            "gpu_available": self.gpu_available,
            "gpu_model": self.gpu_model,
            "model_configured": self.model_configured,
            "model_precision": self.model_precision,
            "active_detector_provider": self.active_detector_provider,
            "fallback_used": self.fallback_used,
            "failure_reason": self.failure_reason,
        }


def detect_openvino_capabilities(
    *,
    requested_device: str,
    model_path: Path | None,
    model_precision: str,
    active_detector_provider: str = "unavailable",
    fallback_used: bool = False,
) -> OpenVinoCapabilityReport:
    if importlib.util.find_spec("openvino") is None:
        return _unavailable(
            model_path=model_path,
            model_precision=model_precision,
            active_detector_provider=active_detector_provider,
            fallback_used=fallback_used,
            reason="openvino_not_installed",
            installed=False,
            version=None,
        )
    version: str | None = None
    try:
        import openvino as ov  # type: ignore[import-untyped]

        version = str(ov.__version__)
        core = ov.Core()
        devices = tuple(str(item) for item in core.available_devices)
        names = {device: _device_name(core, device) for device in devices}
        gpu_device = next((item for item in devices if item.upper().startswith("GPU")), None)
        selected = _resolve_selected_device(requested_device, devices)
        return OpenVinoCapabilityReport(
            installed=True,
            version=version,
            available_devices=devices,
            device_names=names,
            selected_device=selected,
            gpu_available=gpu_device is not None,
            gpu_model=None if gpu_device is None else names.get(gpu_device),
            model_configured=model_path is not None and model_path.is_file(),
            model_precision=model_precision,
            active_detector_provider=active_detector_provider,
            fallback_used=fallback_used,
            failure_reason=(
                None if selected is not None else f"openvino_{requested_device.lower()}_unavailable"
            ),
        )
    except Exception as exc:
        return _unavailable(
            model_path=model_path,
            model_precision=model_precision,
            active_detector_provider=active_detector_provider,
            fallback_used=fallback_used,
            reason=f"openvino_initialization_failed:{type(exc).__name__}",
            installed=True,
            version=version,
        )


def _device_name(core: Any, device: str) -> str:
    try:
        return str(core.get_property(device, "FULL_DEVICE_NAME"))
    except Exception:
        return "unavailable"


def _resolve_selected_device(requested: str, devices: tuple[str, ...]) -> str | None:
    normalized = requested.upper()
    if normalized == "AUTO":
        return "AUTO" if devices else None
    return next((item for item in devices if item.upper().startswith(normalized)), None)


def _unavailable(
    *,
    model_path: Path | None,
    model_precision: str,
    active_detector_provider: str,
    fallback_used: bool,
    reason: str,
    installed: bool,
    version: str | None,
) -> OpenVinoCapabilityReport:
    return OpenVinoCapabilityReport(
        installed=installed,
        version=version,
        available_devices=(),
        device_names={},
        selected_device=None,
        gpu_available=False,
        gpu_model=None,
        model_configured=model_path is not None and model_path.is_file(),
        model_precision=model_precision,
        active_detector_provider=active_detector_provider,
        fallback_used=fallback_used,
        failure_reason=reason,
    )
