from __future__ import annotations

import json
from collections.abc import Mapping

import httpx
import pytest
from pydantic import SecretStr, ValidationError

from visionguard_edge.client import EdgeApiClient
from visionguard_edge.config_cache import ConfigCacheStore
from visionguard_edge.identity import DeviceIdentity


def _identity() -> DeviceIdentity:
    return DeviceIdentity(
        device_id="11111111-1111-1111-1111-111111111111",
        credential=SecretStr("11111111-1111-1111-1111-111111111111.secret"),
        heartbeat_interval_seconds=30,
    )


def _assignment(*, mode: str, alerts_enabled: bool) -> dict[str, object]:
    return {
        "assignment_id": "22222222-2222-2222-2222-222222222222",
        "detection_pack": "helmet",
        "rollout_mode": mode,
        "alerts_enabled": alerts_enabled,
        "model_id": "33333333-3333-3333-3333-333333333333",
        "model_name": "helmet-local",
        "model_type": "object_detection",
        "version": "2026.07.1",
        "sha256": "a" * 64,
        "runtime": "onnxruntime",
        "input_shape": [1, 3, 640, 640],
        "output_contract": {"format": "detections_v1"},
        "supported_classes": ["helmet", "no_helmet"],
        "license": "Apache-2.0",
        "dataset_version": "licensed-2026.07",
        "evaluation_report_version": "eval-2026.07",
        "target_hardware": ["cpu-x86_64"],
    }


def _cloud_config(assignments: list[dict[str, object]]) -> dict[str, object]:
    return {
        "config_revision": 7,
        "server_time": "2026-07-26T12:00:00Z",
        "cameras": [
            {
                "id": "44444444-4444-4444-4444-444444444444",
                "name": "Gate",
                "status": "online",
                "zones": [],
                "model_assignments": assignments,
            }
        ],
    }


def test_config_cache_separates_live_and_shadow_assignments() -> None:
    active = _assignment(mode="active", alerts_enabled=True)
    shadow = _assignment(mode="shadow", alerts_enabled=False)
    shadow["assignment_id"] = "55555555-5555-5555-5555-555555555555"
    cache = ConfigCacheStore.from_cloud_payload(_cloud_config([active, shadow]))
    camera = cache.cameras[0]

    assert camera.live_assignment("helmet") is not None
    assert camera.live_assignment("helmet").rollout_mode == "active"  # type: ignore[union-attr]
    assert len(camera.shadow_assignments("helmet")) == 1
    assert camera.shadow_assignments("helmet")[0].alerts_enabled is False
    serialized = cache.model_dump_json()
    assert "weights" not in serialized and "artifact_uri" not in serialized


def test_config_cache_rejects_shadow_alerts_and_disabled_live_lane() -> None:
    with pytest.raises(ValidationError, match="shadow assignments must never enable"):
        ConfigCacheStore.from_cloud_payload(
            _cloud_config([_assignment(mode="shadow", alerts_enabled=True)])
        )
    with pytest.raises(ValidationError, match="live and canary assignments must enable"):
        ConfigCacheStore.from_cloud_payload(
            _cloud_config([_assignment(mode="canary", alerts_enabled=False)])
        )


def test_model_performance_client_uses_bounded_aggregate_endpoint() -> None:
    report: dict[str, object] = {
        "source_report_id": "edge-aggregate-1",
        "model_id": "33333333-3333-3333-3333-333333333333",
        "source": "production",
        "window_start": "2026-07-25T00:00:00Z",
        "window_end": "2026-07-26T00:00:00Z",
        "camera_count": 1,
        "camera_hours": 24.0,
        "false_alerts_per_camera_hour": 0.02,
        "inference_latency_ms": 31.0,
        "hardware": {"runtime": "onnxruntime"},
    }

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/api/v1/edge/model-performance"
        assert request.headers["authorization"].endswith(".secret")
        body = json.loads(request.content)
        assert isinstance(body, Mapping)
        assert body["source_report_id"] == "edge-aggregate-1"
        assert "frames" not in body and "raw_tensors" not in body
        return httpx.Response(
            200,
            json={
                "data": {
                    "id": "66666666-6666-6666-6666-666666666666",
                    "source_report_id": "edge-aggregate-1",
                    "model_id": "33333333-3333-3333-3333-333333333333",
                    "assignment_id": None,
                }
            },
        )

    client = EdgeApiClient("http://backend.test/api/v1", transport=httpx.MockTransport(handler))
    result = client.submit_model_performance(_identity(), report=report)
    assert result.source_report_id == "edge-aggregate-1"
