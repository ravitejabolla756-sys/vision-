from __future__ import annotations

import os
import platform
import shutil
import subprocess
from collections.abc import Callable
from dataclasses import asdict, dataclass


@dataclass(frozen=True, slots=True)
class CommandProbe:
    return_code: int
    stdout: str = ""


CommandRunner = Callable[[tuple[str, ...]], CommandProbe]
ExecutableResolver = Callable[[str], str | None]


@dataclass(frozen=True, slots=True)
class NvidiaCapabilityReport:
    operating_system: str
    nvidia_gpu_available: bool
    cuda_available: bool
    cuda_toolkit_available: bool
    tensorrt_available: bool
    deepstream_available: bool
    nvidia_container_toolkit_available: bool
    gpu_model: str | None
    gpu_memory_mb: int | None
    supported_inference_precisions: tuple[str, ...]
    active_detector_provider: str
    remediation: tuple[str, ...]

    def safe_payload(self) -> dict[str, object]:
        payload = asdict(self)
        payload["supported_inference_precisions"] = list(self.supported_inference_precisions)
        payload["remediation"] = list(self.remediation)
        return payload


def detect_nvidia_capabilities(
    *,
    active_detector_provider: str,
    resolve_executable: ExecutableResolver = shutil.which,
    run_command: CommandRunner | None = None,
) -> NvidiaCapabilityReport:
    runner = run_command or _run_command
    nvidia_smi = resolve_executable("nvidia-smi")
    nvcc = resolve_executable("nvcc")
    trtexec = resolve_executable("trtexec")
    deepstream = resolve_executable("deepstream-app")
    nvidia_ctk = resolve_executable("nvidia-ctk")

    gpu_model: str | None = None
    gpu_memory_mb: int | None = None
    nvidia_smi_ready = False
    cuda_available = False
    if nvidia_smi is not None:
        summary = runner((nvidia_smi,))
        nvidia_smi_ready = summary.return_code == 0
        cuda_available = nvidia_smi_ready and "CUDA Version" in summary.stdout
        query = runner(
            (
                nvidia_smi,
                "--query-gpu=name,memory.total",
                "--format=csv,noheader,nounits",
            )
        )
        if query.return_code == 0:
            first_line = next(
                (line.strip() for line in query.stdout.splitlines() if line.strip()),
                "",
            )
            if first_line:
                name, separator, memory = first_line.rpartition(",")
                gpu_model = name.strip() if separator else first_line
                if separator:
                    try:
                        gpu_memory_mb = int(float(memory.strip()))
                    except ValueError:
                        gpu_memory_mb = None

    cuda_toolkit_available = _probe_version(nvcc, ("--version",), runner)
    tensorrt_available = _probe_version(trtexec, ("--version",), runner)
    deepstream_available = _probe_version(deepstream, ("--version-all",), runner)
    container_toolkit_available = _probe_version(nvidia_ctk, ("--version",), runner)
    gpu_available = nvidia_smi_ready and gpu_model is not None

    precisions: list[str] = []
    if gpu_available:
        precisions.append("FP32")
    if gpu_available and tensorrt_available:
        precisions.extend(("FP16", "INT8"))

    remediation: list[str] = []
    if not gpu_available:
        remediation.append(
            "No usable NVIDIA GPU was detected; keep EDGE_DETECTOR_PROVIDER=onnx_cpu."
        )
    if gpu_available and not cuda_available:
        remediation.append("Install a compatible NVIDIA driver exposing the CUDA runtime.")
    if not cuda_toolkit_available:
        remediation.append("Install the CUDA toolkit only when local engine tooling requires it.")
    if not tensorrt_available:
        remediation.append("Install a supported TensorRT release before loading TAO engines.")
    if not deepstream_available:
        remediation.append(
            "Install a supported DeepStream release or run the approved local DeepStream service."
        )
    if not container_toolkit_available:
        remediation.append("Install NVIDIA Container Toolkit before the container deployment gate.")
    if active_detector_provider != "nvidia_deepstream":
        remediation.append(
            f"Active detector provider is {active_detector_provider}; "
            "NVIDIA is not serving inference."
        )

    return NvidiaCapabilityReport(
        operating_system=f"{platform.system()} {platform.release()}".strip(),
        nvidia_gpu_available=gpu_available,
        cuda_available=cuda_available,
        cuda_toolkit_available=cuda_toolkit_available,
        tensorrt_available=tensorrt_available,
        deepstream_available=deepstream_available,
        nvidia_container_toolkit_available=container_toolkit_available,
        gpu_model=gpu_model,
        gpu_memory_mb=gpu_memory_mb,
        supported_inference_precisions=tuple(precisions),
        active_detector_provider=active_detector_provider,
        remediation=tuple(remediation),
    )


def _probe_version(
    executable: str | None,
    arguments: tuple[str, ...],
    runner: CommandRunner,
) -> bool:
    return executable is not None and runner((executable, *arguments)).return_code == 0


def _run_command(command: tuple[str, ...]) -> CommandProbe:
    creation_flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    try:
        completed = subprocess.run(
            command,
            check=False,
            capture_output=True,
            text=True,
            timeout=4,
            shell=False,
            creationflags=creation_flags,
        )
    except (OSError, subprocess.SubprocessError):
        return CommandProbe(return_code=1)
    output = (completed.stdout or completed.stderr or "")[:4096]
    return CommandProbe(return_code=completed.returncode, stdout=output)
