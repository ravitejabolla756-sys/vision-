from __future__ import annotations

import json
import uuid
from io import StringIO
from pathlib import Path

from _pytest.monkeypatch import MonkeyPatch
from pydantic import SecretStr
from pytest import CaptureFixture

from visionguard_edge import __version__
from visionguard_edge.cli import (
    _content_type,
    _simulated_event_payload,
    _simulated_metric_payloads,
    main,
)
from visionguard_edge.client import PairingResult
from visionguard_edge.credentials import CameraCredentialInput, CameraCredentialStatus
from visionguard_edge.identity import DeviceIdentity


class FakeConfigCache:
    path = "config.json"

    def load(self) -> None:
        return None


def test_version_command(capsys: CaptureFixture[str], monkeypatch: MonkeyPatch) -> None:
    monkeypatch.setattr("sys.argv", ["visionguard-edge", "version"])

    exit_code = main()

    captured = capsys.readouterr()
    assert exit_code == 0
    assert captured.out.strip() == __version__


def test_health_command(capsys: CaptureFixture[str], monkeypatch: MonkeyPatch) -> None:
    monkeypatch.setattr("sys.argv", ["visionguard-edge", "health"])

    exit_code = main()

    payload = json.loads(capsys.readouterr().out)
    assert exit_code == 0
    assert payload["status"] == "ok"
    assert payload["service"] == "visionguard-edge"


def test_status_command_outputs_safe_fields(
    capsys: CaptureFixture[str], monkeypatch: MonkeyPatch
) -> None:
    class FakeStore:
        def load(self) -> DeviceIdentity:
            return DeviceIdentity(
                device_id="11111111-1111-1111-1111-111111111111",
                credential=SecretStr("private-secret"),
                heartbeat_interval_seconds=30,
            )

    class FakeClient:
        def me(self, _identity: DeviceIdentity) -> dict[str, object]:
            return {
                "status": "online",
                "display_name": "Main Edge",
                "last_heartbeat_at": "2026-07-13T00:00:00Z",
            }

    monkeypatch.setattr("sys.argv", ["visionguard-edge", "status"])
    monkeypatch.setattr(
        "visionguard_edge.cli._components",
        lambda _settings: (FakeStore(), FakeClient(), FakeConfigCache()),
    )

    exit_code = main()

    output = capsys.readouterr().out
    assert exit_code == 0
    assert json.loads(output)["status"] == "online"
    assert "private-secret" not in output


def test_run_command_shuts_down_cleanly(
    capsys: CaptureFixture[str], monkeypatch: MonkeyPatch
) -> None:
    class FakeStore:
        def load(self) -> DeviceIdentity:
            return DeviceIdentity(
                device_id="11111111-1111-1111-1111-111111111111",
                credential=SecretStr("private-secret"),
                heartbeat_interval_seconds=30,
            )

    class FakeRunner:
        def run(self, _identity: DeviceIdentity) -> None:
            raise KeyboardInterrupt

    monkeypatch.setattr("sys.argv", ["visionguard-edge", "run"])
    monkeypatch.setattr(
        "visionguard_edge.cli._components",
        lambda _settings: (FakeStore(), object(), FakeConfigCache()),
    )
    monkeypatch.setattr(
        "visionguard_edge.cli._runner",
        lambda _settings, _store, _client: FakeRunner(),
    )

    exit_code = main()

    assert exit_code == 0
    assert json.loads(capsys.readouterr().out)["status"] == "stopped"


def test_pair_command_persists_but_never_prints_credential(
    capsys: CaptureFixture[str], monkeypatch: MonkeyPatch
) -> None:
    saved: list[DeviceIdentity] = []

    class FakeStore:
        def exists(self) -> bool:
            return False

        def save(self, identity: DeviceIdentity, *, force: bool = False) -> None:
            assert force is False
            saved.append(identity)

    class FakeClient:
        def pair(self, **_kwargs: object) -> PairingResult:
            return PairingResult(
                device_id="11111111-1111-1111-1111-111111111111",
                credential="11111111-1111-1111-1111-111111111111.private-secret",
                heartbeat_interval_seconds=30,
            )

    monkeypatch.setattr(
        "sys.argv",
        ["visionguard-edge", "pair", "--code-stdin", "--name", "Main Edge"],
    )
    monkeypatch.setattr("sys.stdin", StringIO("one-time-pairing-code\n"))
    monkeypatch.setattr(
        "visionguard_edge.cli._components",
        lambda _settings: (FakeStore(), FakeClient(), FakeConfigCache()),
    )

    exit_code = main()

    output = capsys.readouterr().out
    assert exit_code == 0
    assert len(saved) == 1
    assert saved[0].credential.get_secret_value().endswith("private-secret")
    assert "private-secret" not in output
    assert "one-time-pairing-code" not in output


def test_simulated_event_payload_is_safe_and_explicitly_simulated() -> None:
    payload = _simulated_event_payload(
        camera_id="camera-1",
        event_type="intrusion",
        confidence=0.88,
        zone_id="zone-1",
        person_count=1,
    )

    assert payload["edge_event_id"]
    assert payload["event_type"] == "intrusion"
    assert payload["metadata"] == {
        "simulated": True,
        "source": "edge_simulator",
        "detection_boxes": [
            {"x": 0.35, "y": 0.2, "width": 0.2, "height": 0.45, "confidence": 0.88}
        ],
    }
    assert "credential" not in json.dumps(payload).lower()


def test_simulated_metric_payloads_are_deterministic_and_aggregate_only() -> None:
    payloads = _simulated_metric_payloads(
        camera_id="camera-1",
        zone_id="zone-1",
        metric_type="occupancy",
        start="2026-07-13T10:00:00Z",
        count=2,
        seed=7,
        bucket_seconds=60,
        base_value=10,
    )

    assert [payload["bucket_start"] for payload in payloads] == [
        "2026-07-13T10:00:00Z",
        "2026-07-13T10:01:00Z",
    ]
    assert payloads[0]["idempotency_key"] == "sim-metric:camera-1:zone-1:occupancy:1783936800"
    serialized = json.dumps(payloads).lower()
    assert "event_type" not in serialized
    assert "rtsp" not in serialized
    assert "frame" not in serialized


def test_media_content_type_validation() -> None:
    assert _content_type(media_type="snapshot", path=Path("a.jpg")) == "image/jpeg"
    assert _content_type(media_type="clip", path=Path("a.mp4")) == "video/mp4"


def test_camera_credentials_set_uses_hidden_secret_and_prints_safe_status(
    capsys: CaptureFixture[str], monkeypatch: MonkeyPatch
) -> None:
    camera_id = "11111111-1111-1111-1111-111111111111"
    captured: dict[str, str] = {}

    class FakeCredentialStore:
        def set(self, credential: CameraCredentialInput) -> CameraCredentialStatus:
            captured["host"] = credential.host
            password = credential.password
            assert password is not None
            captured["password"] = password.get_secret_value()
            return CameraCredentialStatus(
                camera_id=uuid.UUID(camera_id),
                configured=True,
                version=1,
                updated_at=1.0,
            )

    monkeypatch.setattr(
        "sys.argv",
        [
            "visionguard-edge",
            "camera-credentials",
            "set",
            "--camera-id",
            camera_id,
            "--url",
            "rtsp://camera.local/stream",
        ],
    )
    monkeypatch.setattr("builtins.input", lambda _prompt: "operator")
    monkeypatch.setattr("getpass.getpass", lambda _prompt: "private-password")
    monkeypatch.setattr(
        "visionguard_edge.cli._credential_store",
        lambda _settings: FakeCredentialStore(),
    )

    exit_code = main()

    output = capsys.readouterr().out
    assert exit_code == 0
    assert captured == {"host": "camera.local", "password": "private-password"}
    assert "camera.local" not in output
    assert "operator" not in output
    assert "private-password" not in output
    assert json.loads(output)["configured"] is True


def test_hardware_profiles_command_is_safe_and_gpu_optional(
    capsys: CaptureFixture[str], monkeypatch: MonkeyPatch
) -> None:
    monkeypatch.setattr("sys.argv", ["visionguard-edge", "hardware-profiles"])

    exit_code = main()

    payload = json.loads(capsys.readouterr().out)
    assert exit_code == 0
    assert payload["gpu_required"] is False
    assert {item["name"] for item in payload["profiles"]} == {
        "cpu-development",
        "intel-openvino",
        "nvidia-cuda",
        "nvidia-tensorrt-future",
    }
    assert "credential" not in json.dumps(payload).lower()
