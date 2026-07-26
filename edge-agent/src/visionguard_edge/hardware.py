from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class HardwareProfileName(StrEnum):
    CPU_DEVELOPMENT = "cpu-development"
    INTEL_OPENVINO = "intel-openvino"
    NVIDIA_CUDA = "nvidia-cuda"
    NVIDIA_TENSORRT_FUTURE = "nvidia-tensorrt-future"


@dataclass(frozen=True, slots=True)
class HardwareProfile:
    name: HardwareProfileName
    description: str
    provider_priority: tuple[str, ...]
    max_streams: int
    capture_fps: float
    inference_fps: float
    inference_workers: int
    per_model_concurrency: int
    max_frame_buffer_bytes: int
    production_supported: bool
    batch_inference_enabled: bool = False


@dataclass(frozen=True, slots=True)
class ProviderResolution:
    requested: tuple[str, ...]
    selected: tuple[str, ...]
    unavailable: tuple[str, ...]
    fallback_used: bool

    @property
    def primary(self) -> str:
        return self.selected[0]


_PROFILES: dict[HardwareProfileName, HardwareProfile] = {
    HardwareProfileName.CPU_DEVELOPMENT: HardwareProfile(
        name=HardwareProfileName.CPU_DEVELOPMENT,
        description="Portable CPU-only development and low-camera-count validation.",
        provider_priority=("CPUExecutionProvider",),
        max_streams=4,
        capture_fps=2.0,
        inference_fps=1.0,
        inference_workers=1,
        per_model_concurrency=1,
        max_frame_buffer_bytes=128 * 1024 * 1024,
        production_supported=True,
    ),
    HardwareProfileName.INTEL_OPENVINO: HardwareProfile(
        name=HardwareProfileName.INTEL_OPENVINO,
        description="Intel iGPU/CPU acceleration when the OpenVINO provider is installed.",
        provider_priority=("OpenVINOExecutionProvider", "CPUExecutionProvider"),
        max_streams=8,
        capture_fps=3.0,
        inference_fps=2.0,
        inference_workers=2,
        per_model_concurrency=2,
        max_frame_buffer_bytes=256 * 1024 * 1024,
        production_supported=True,
    ),
    HardwareProfileName.NVIDIA_CUDA: HardwareProfile(
        name=HardwareProfileName.NVIDIA_CUDA,
        description="NVIDIA CUDA acceleration with explicit CPU fallback.",
        provider_priority=("CUDAExecutionProvider", "CPUExecutionProvider"),
        max_streams=16,
        capture_fps=4.0,
        inference_fps=3.0,
        inference_workers=3,
        per_model_concurrency=2,
        max_frame_buffer_bytes=512 * 1024 * 1024,
        production_supported=True,
    ),
    HardwareProfileName.NVIDIA_TENSORRT_FUTURE: HardwareProfile(
        name=HardwareProfileName.NVIDIA_TENSORRT_FUTURE,
        description=(
            "Future TensorRT/DeepStream path. Policy is defined, but this Python runtime is not "
            "approved as a production DeepStream implementation."
        ),
        provider_priority=(
            "TensorrtExecutionProvider",
            "CUDAExecutionProvider",
            "CPUExecutionProvider",
        ),
        max_streams=16,
        capture_fps=4.0,
        inference_fps=3.0,
        inference_workers=3,
        per_model_concurrency=2,
        max_frame_buffer_bytes=512 * 1024 * 1024,
        production_supported=False,
    ),
}


def hardware_profiles() -> tuple[HardwareProfile, ...]:
    return tuple(_PROFILES[name] for name in HardwareProfileName)


def hardware_profile(name: str | HardwareProfileName) -> HardwareProfile:
    try:
        key = HardwareProfileName(name)
    except ValueError as exc:
        allowed = ", ".join(item.value for item in HardwareProfileName)
        raise ValueError(f"Unknown hardware profile. Expected one of: {allowed}.") from exc
    return _PROFILES[key]


def resolve_execution_providers(
    profile: HardwareProfile,
    available: list[str] | tuple[str, ...],
    *,
    allow_fallback: bool,
) -> ProviderResolution:
    available_set = set(available)
    selected = tuple(item for item in profile.provider_priority if item in available_set)
    unavailable = tuple(item for item in profile.provider_priority if item not in available_set)
    if not selected:
        raise RuntimeError("No approved ONNX execution provider is available for this profile.")
    fallback_used = selected[0] != profile.provider_priority[0]
    if fallback_used and not allow_fallback:
        raise RuntimeError(
            "The profile primary execution provider is unavailable and fallback is disabled."
        )
    return ProviderResolution(
        requested=profile.provider_priority,
        selected=selected,
        unavailable=unavailable,
        fallback_used=fallback_used,
    )
