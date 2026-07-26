from __future__ import annotations

import importlib
import json
import os
import platform
import shutil
import subprocess
import tempfile
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from visionguard_edge.runtime_factory import ProductionRuntimeBundle


class SoakConfigurationError(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class SoakOptions:
    camera_count: int
    duration_seconds: float
    output_path: Path

    def __post_init__(self) -> None:
        if self.camera_count not in {1, 4, 8}:
            raise SoakConfigurationError("Soak camera count must be 1, 4, or 8.")
        if self.duration_seconds <= 0:
            raise SoakConfigurationError("Soak duration must be positive.")


def run_soak_test(bundle: ProductionRuntimeBundle, options: SoakOptions) -> dict[str, Any]:
    configured = len(bundle.runtime.manager.configured_work())
    if options.camera_count > bundle.max_streams:
        raise SoakConfigurationError("The hardware profile does not permit this camera count.")
    if configured < options.camera_count:
        raise SoakConfigurationError("The local cache has fewer configured cameras than requested.")
    bundle.runtime.max_streams = options.camera_count

    samples: list[int] = []
    sample_stop = threading.Event()
    sampler = threading.Thread(
        target=_sample_memory,
        args=(samples, sample_stop),
        name="visionguard-soak-resource-sampler",
        daemon=False,
    )
    initial_rss = process_rss_bytes()
    process_started = time.process_time()
    wall_started = time.monotonic()
    sampler.start()
    try:
        snapshot = bundle.runtime.run(duration_seconds=options.duration_seconds)
    finally:
        sample_stop.set()
        sampler.join(timeout=5.0)
    elapsed = max(0.001, time.monotonic() - wall_started)
    final_rss = process_rss_bytes()
    cpu_percent = (time.process_time() - process_started) / elapsed * 100.0
    scheduler = snapshot.scheduler
    streams = snapshot.streams
    report: dict[str, Any] = {
        "schema_version": 1,
        "measured_at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "hardware_profile": bundle.profile.name.value,
        "platform": platform.platform(),
        "camera_count": options.camera_count,
        "target_duration_seconds": options.duration_seconds,
        "measured_duration_seconds": elapsed,
        "uptime_seconds": snapshot.uptime_seconds,
        "stream_reconnects": streams.get("reconnects"),
        "memory_initial_bytes": initial_rss,
        "memory_final_bytes": final_rss,
        "memory_peak_bytes": max(samples + [initial_rss, final_rss]),
        "memory_growth_bytes": final_rss - initial_rss,
        "dropped_frames": {
            "overwritten": scheduler["dropped_overwritten_frames"],
            "stale": scheduler["dropped_stale_frames"],
            "capacity": scheduler["dropped_capacity_frames"],
            "shutdown": scheduler["dropped_shutdown_frames"],
        },
        "average_inference_latency_ms": scheduler["average_inference_latency_ms"],
        "maximum_inference_latency_ms": scheduler["maximum_inference_latency_ms"],
        "average_event_latency_ms": scheduler["average_event_latency_ms"],
        "process_cpu_percent_of_one_core": cpu_percent,
        "gpu": query_nvidia_gpu(),
        "outbox_backlog": snapshot.outbox_depth,
        "ffmpeg_process_leaks": streams.get("ffmpeg_process_leaks"),
        "capture_thread_leaks": snapshot.leaked_capture_threads,
        "active_ffmpeg_after_shutdown": streams.get("ffmpeg_processes"),
        "inference_failures": scheduler["inference_failures"],
        "batch_inference_enabled": False,
    }
    _write_atomic_json(options.output_path, report)
    return report


def process_rss_bytes() -> int:
    if os.name == "nt":
        import ctypes
        from ctypes import wintypes

        class PROCESS_MEMORY_COUNTERS(ctypes.Structure):
            _fields_ = [
                ("cb", wintypes.DWORD),
                ("PageFaultCount", wintypes.DWORD),
                ("PeakWorkingSetSize", ctypes.c_size_t),
                ("WorkingSetSize", ctypes.c_size_t),
                ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                ("PagefileUsage", ctypes.c_size_t),
                ("PeakPagefileUsage", ctypes.c_size_t),
            ]

        counters = PROCESS_MEMORY_COUNTERS()
        counters.cb = ctypes.sizeof(counters)
        handle = ctypes.windll.kernel32.GetCurrentProcess()
        if ctypes.windll.psapi.GetProcessMemoryInfo(handle, ctypes.byref(counters), counters.cb):
            return int(counters.WorkingSetSize)
        return 0
    try:
        resource_module = importlib.import_module("resource")
        getrusage = resource_module.getrusage
        usage_self = resource_module.RUSAGE_SELF
        value = getrusage(usage_self).ru_maxrss
        return int(value * (1024 if platform.system() != "Darwin" else 1))
    except (ImportError, OSError):
        return 0


def query_nvidia_gpu() -> dict[str, Any] | None:
    executable = shutil.which("nvidia-smi")
    if executable is None:
        return None
    try:
        result = subprocess.run(
            [
                executable,
                "--query-gpu=utilization.gpu,memory.used,memory.total",
                "--format=csv,noheader,nounits",
            ],
            capture_output=True,
            text=True,
            timeout=5.0,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    if result.returncode != 0:
        return None
    first = result.stdout.splitlines()[0].split(",")
    if len(first) != 3:
        return None
    try:
        return {
            "utilization_percent": float(first[0].strip()),
            "memory_used_mb": float(first[1].strip()),
            "memory_total_mb": float(first[2].strip()),
        }
    except ValueError:
        return None


def _sample_memory(samples: list[int], stop_event: threading.Event) -> None:
    while not stop_event.wait(1.0):
        samples.append(process_rss_bytes())


def _write_atomic_json(path: Path, report: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, raw_path = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    temporary = Path(raw_path)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            json.dump(report, handle, indent=2, sort_keys=True)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)
