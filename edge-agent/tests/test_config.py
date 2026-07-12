from pathlib import Path

from pytest import MonkeyPatch

from visionguard_edge.config import EdgeSettings


def test_settings_ignore_unrelated_shared_environment_values(
    tmp_path: Path, monkeypatch: MonkeyPatch
) -> None:
    monkeypatch.delenv("EDGE_AGENT_DEVICE_ID", raising=False)
    env_file = tmp_path / ".env"
    env_file.write_text(
        "\n".join(
            (
                "EDGE_AGENT_DEVICE_ID=edge-test-001",
                "EDGE_AGENT_CLOUD_API_URL=http://localhost:8000/api/v1",
                "BACKEND_PORT=8000",
                "POSTGRES_DB=test",
            )
        ),
        encoding="utf-8",
    )

    settings = EdgeSettings(_env_file=env_file)  # type: ignore[call-arg]

    assert settings.device_id == "edge-test-001"
