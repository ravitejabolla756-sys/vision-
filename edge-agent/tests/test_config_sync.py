from __future__ import annotations

import json
from collections.abc import Mapping
from pathlib import Path

import httpx
import pytest
from pydantic import SecretStr

from visionguard_edge.client import EdgeApiClient, EdgeAuthenticationError
from visionguard_edge.config_cache import ConfigCacheError, ConfigCacheStore, EdgeConfigCache
from visionguard_edge.identity import DeviceIdentity


def _identity() -> DeviceIdentity:
    return DeviceIdentity(
        device_id="11111111-1111-1111-1111-111111111111",
        credential=SecretStr("11111111-1111-1111-1111-111111111111.secret"),
        heartbeat_interval_seconds=30,
    )


def _transport(payload: Mapping[str, object], status_code: int = 200) -> httpx.MockTransport:
    def handler(request: httpx.Request) -> httpx.Response:
        assert (
            request.headers.get("authorization")
            == "Bearer 11111111-1111-1111-1111-111111111111.secret"
        )
        return httpx.Response(status_code, json=payload)

    return httpx.MockTransport(handler)


def test_fetch_config_and_atomic_cache_without_credential_duplication(tmp_path: Path) -> None:
    payload = {
        "data": {
            "config_revision": 2,
            "unchanged": False,
            "server_time": "2026-07-13T12:00:00Z",
            "cameras": [
                {
                    "id": "22222222-2222-2222-2222-222222222222",
                    "name": "Gate 1",
                    "location_name": "Main Gate",
                    "status": "online",
                    "object_counting": {
                        "counting_enabled": True,
                        "counting_modes": ["line_crossing"],
                        "count_classes": ["person", "car"],
                        "confidence_thresholds": {"person": 0.4, "car": 0.3},
                        "target_inference_fps": 2.0,
                    },
                    "zones": [
                        {
                            "id": "33333333-3333-3333-3333-333333333333",
                            "name": "Restricted",
                            "zone_type": "restricted",
                            "normalized_polygon": [
                                {"x": 0.1, "y": 0.1},
                                {"x": 0.8, "y": 0.1},
                                {"x": 0.8, "y": 0.8},
                            ],
                        }
                    ],
                }
            ],
        }
    }
    client = EdgeApiClient(base_url="http://test/api/v1", transport=_transport(payload))
    result = client.fetch_config(_identity())
    store = ConfigCacheStore(tmp_path / "config.json")
    saved = store.save(ConfigCacheStore.from_cloud_payload(result.model_dump(mode="json")))

    assert saved is True
    cached = store.load()
    assert cached is not None
    assert cached.config_revision == 2
    assert cached.cameras[0].name == "Gate 1"
    assert cached.cameras[0].object_counting is not None
    assert cached.cameras[0].object_counting.count_classes == ["person", "car"]
    assert "secret" not in store.path.read_text(encoding="utf-8")


def test_unchanged_configuration_avoids_rewrite(tmp_path: Path) -> None:
    store = ConfigCacheStore(tmp_path / "config.json")
    cache = EdgeConfigCache(config_revision=3, server_time="2026-07-13T12:00:00Z", cameras=[])
    assert store.save(cache) is True
    before = store.path.stat().st_mtime_ns
    assert store.save(cache) is False
    assert store.path.stat().st_mtime_ns == before


def test_corrupted_cache_raises_safe_error(tmp_path: Path) -> None:
    path = tmp_path / "config.json"
    path.write_text("{bad json", encoding="utf-8")
    store = ConfigCacheStore(path)

    with pytest.raises(ConfigCacheError):
        store.load()


def test_camera_health_client_and_auth_rejection() -> None:
    ok_client = EdgeApiClient(
        base_url="http://test/api/v1",
        transport=_transport({"data": {"accepted_count": 1, "rejected_count": 0, "results": []}}),
    )
    result = ok_client.submit_camera_health(
        _identity(),
        reports=[
            {
                "report_id": "44444444-4444-4444-4444-444444444444",
                "camera_id": "22222222-2222-2222-2222-222222222222",
                "status": "online",
            }
        ],
    )

    rejected_client = EdgeApiClient(
        base_url="http://test/api/v1",
        transport=_transport({"error": {"message": "rejected"}}, status_code=401),
    )

    assert result.accepted_count == 1
    with pytest.raises(EdgeAuthenticationError):
        rejected_client.fetch_config(_identity())


def test_cache_schema_rejects_secret_fields(tmp_path: Path) -> None:
    path = tmp_path / "config.json"
    path.write_text(
        json.dumps(
            {
                "config_revision": 1,
                "server_time": "2026-07-13T12:00:00Z",
                "credential": "must-not-exist",
                "cameras": [],
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(ConfigCacheError):
        ConfigCacheStore(path).load()
