from pathlib import Path

from pytest import MonkeyPatch

from app.core.config import Settings
from app.db.session import get_engine


def test_settings_ignore_unrelated_shared_environment_values(
    tmp_path: Path, monkeypatch: MonkeyPatch
) -> None:
    monkeypatch.delenv("BACKEND_OBJECT_STORAGE_BUCKET", raising=False)
    env_file = tmp_path / ".env"
    env_file.write_text(
        "\n".join(
            (
                "BACKEND_DATABASE_URL=postgresql+psycopg://test:test@localhost/test",
                "BACKEND_REDIS_URL=redis://localhost:6379/0",
                "BACKEND_OBJECT_STORAGE_ENDPOINT=http://localhost:9000",
                "BACKEND_OBJECT_STORAGE_ACCESS_KEY=test-access-key",
                "BACKEND_OBJECT_STORAGE_SECRET_KEY=test-secret-key",
                "BACKEND_OBJECT_STORAGE_BUCKET=test-bucket",
                "BACKEND_AUTH_SECRET_KEY=test-auth-secret",
                "EDGE_AGENT_DEVICE_ID=edge-test-001",
                "POSTGRES_DB=test",
            )
        ),
        encoding="utf-8",
    )

    settings = Settings(_env_file=env_file)

    assert settings.object_storage_bucket == "test-bucket"


def test_database_engine_hides_query_parameters() -> None:
    assert get_engine().hide_parameters is True
