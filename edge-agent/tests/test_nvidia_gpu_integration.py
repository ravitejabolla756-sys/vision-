from __future__ import annotations

import os

import pytest

from visionguard_edge.nvidia_capabilities import detect_nvidia_capabilities

pytestmark = pytest.mark.nvidia_gpu


@pytest.mark.skipif(
    os.getenv("VISIONGUARD_RUN_NVIDIA_GPU_TESTS") != "1",
    reason="requires explicit opt-in on an approved NVIDIA DeepStream test host",
)
def test_approved_host_has_nvidia_deepstream_and_tensorrt() -> None:
    report = detect_nvidia_capabilities(active_detector_provider="nvidia_deepstream")

    assert report.nvidia_gpu_available is True
    assert report.tensorrt_available is True
    assert report.deepstream_available is True
