"""Local ONNX Runtime adapter with integrity and provider-policy enforcement."""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

import numpy as np
import onnxruntime as ort  # type: ignore[import-untyped]

from visionguard_edge.detection.contracts import (
    DetectorInferenceError,
    DetectorNotAvailableError,
    InferenceRuntime,
    ModelDescriptor,
)


class OnnxInferenceRuntime(InferenceRuntime):
    def __init__(
        self,
        enable_gpu: bool = False,
        *,
        provider_order: tuple[str, ...] | None = None,
        allow_fallback: bool = True,
        gpu_memory_limit_bytes: int | None = None,
    ) -> None:
        self.enable_gpu = enable_gpu
        self.provider_order = provider_order
        self.allow_fallback = allow_fallback
        self.gpu_memory_limit_bytes = gpu_memory_limit_bytes
        self._session: ort.InferenceSession | None = None
        self._descriptor: ModelDescriptor | None = None
        self._requested_providers: tuple[str, ...] = ()
        self._unavailable_providers: tuple[str, ...] = ()
        self._fallback_used = False

    def initialize(self, descriptor: ModelDescriptor) -> None:
        self._descriptor = descriptor
        model_path = Path(descriptor.model_path)
        if not model_path.is_file():
            raise DetectorNotAvailableError("Model file not found at the configured path.")
        if model_path.suffix.lower() != ".onnx":
            raise DetectorNotAvailableError("Model is not a valid .onnx file.")
        if model_path.stat().st_size > 500 * 1024 * 1024:
            raise DetectorNotAvailableError("Model file exceeds secure size boundaries.")
        if descriptor.expected_sha256:
            actual_sha256 = self._compute_sha256(model_path)
            if actual_sha256.lower() != descriptor.expected_sha256.lower():
                raise DetectorNotAvailableError("Model SHA-256 verification failed.")

        requested = self.provider_order
        if requested is None:
            requested = (
                ("CUDAExecutionProvider", "CPUExecutionProvider")
                if self.enable_gpu
                else ("CPUExecutionProvider",)
            )
        available = set(ort.get_available_providers())
        selected = tuple(provider for provider in requested if provider in available)
        unavailable = tuple(provider for provider in requested if provider not in available)
        if not selected:
            raise DetectorNotAvailableError("No approved ONNX execution provider is available.")
        fallback_used = selected[0] != requested[0]
        if fallback_used and not self.allow_fallback:
            raise DetectorNotAvailableError(
                "The primary ONNX execution provider is unavailable and fallback is disabled."
            )
        self._requested_providers = requested
        self._unavailable_providers = unavailable
        self._fallback_used = fallback_used
        try:
            session_providers: list[Any] = []
            for provider in selected:
                if provider == "CUDAExecutionProvider" and self.gpu_memory_limit_bytes:
                    session_providers.append(
                        (
                            provider,
                            {
                                "gpu_mem_limit": str(self.gpu_memory_limit_bytes),
                                "arena_extend_strategy": "kSameAsRequested",
                            },
                        )
                    )
                else:
                    session_providers.append(provider)
            self._session = ort.InferenceSession(str(model_path), providers=session_providers)
        except Exception as exc:
            raise DetectorNotAvailableError("Failed to load the approved ONNX model.") from exc

    def warm_up(self, *, input_width: int, input_height: int, runs: int) -> None:
        if runs <= 0:
            return
        if self._session is None:
            raise DetectorInferenceError("ONNX session is not initialized.")
        input_name = self._session.get_inputs()[0].name
        tensor = np.zeros((1, 3, input_height, input_width), dtype=np.float32)
        try:
            for _ in range(runs):
                self._session.run(None, {input_name: tensor})
        except Exception as exc:
            raise DetectorInferenceError("ONNX Runtime warm-up failed.") from exc

    def run_inference(self, inputs: dict[str, Any]) -> Any:
        if not self._session:
            raise DetectorInferenceError("ONNX session is not initialized.")
        for input_meta in self._session.get_inputs():
            name = input_meta.name
            expected_shape = input_meta.shape
            if name in inputs:
                actual_shape = list(inputs[name].shape)
                if len(expected_shape) != len(actual_shape):
                    raise DetectorInferenceError(f"Input '{name}' rank mismatch.")
                for exp_dim, act_dim in zip(expected_shape, actual_shape, strict=True):
                    if isinstance(exp_dim, int) and exp_dim != act_dim:
                        raise DetectorInferenceError(
                            f"Input '{name}' shape mismatch. Expected {expected_shape}, "
                            f"got {actual_shape}"
                        )
        try:
            return self._session.run(None, inputs)
        except Exception as exc:
            raise DetectorInferenceError("ONNX Runtime execution failed.") from exc

    def get_info(self) -> dict[str, Any]:
        if not self._session:
            return {
                "status": "uninitialized",
                "providers": [],
                "selected_provider": None,
                "requested_providers": list(self._requested_providers),
                "fallback_used": False,
            }
        providers = self._session.get_providers()
        return {
            "status": "ready",
            "providers": providers,
            "selected_provider": providers[0] if providers else None,
            "requested_providers": list(self._requested_providers),
            "unavailable_providers": list(self._unavailable_providers),
            "fallback_used": self._fallback_used,
        }

    @staticmethod
    def _compute_sha256(file_path: Path) -> str:
        sha256 = hashlib.sha256()
        with file_path.open("rb") as handle:
            for block in iter(lambda: handle.read(65_536), b""):
                sha256.update(block)
        return sha256.hexdigest()
