from __future__ import annotations

from pathlib import Path

from alembic.config import Config
from pytest import MonkeyPatch
from sqlalchemy import create_engine, inspect, text

from alembic import command
from app.core.config import reset_settings_cache
from app.db.session import reset_engine_cache


def make_alembic_config(database_url: str) -> Config:
    config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    config.set_main_option("script_location", str(Path(__file__).resolve().parents[1] / "alembic"))
    config.set_main_option("sqlalchemy.url", database_url)
    return config


def test_alembic_upgrade_and_current(tmp_path: Path, monkeypatch: MonkeyPatch) -> None:
    database_url = f"sqlite+pysqlite:///{tmp_path / 'upgrade.db'}"
    monkeypatch.setenv("BACKEND_DATABASE_URL", database_url)
    reset_settings_cache()
    reset_engine_cache()
    config = make_alembic_config(database_url)

    command.upgrade(config, "head")
    command.current(config)

    engine = create_engine(database_url)
    with engine.connect() as connection:
        tables = inspect(connection).get_table_names()
        current_revision = connection.execute(
            text("SELECT version_num FROM alembic_version")
        ).scalar_one()

    assert "organizations" in tables
    assert "events" in tables
    assert current_revision == "20250706_01"


def test_alembic_downgrade_to_base(tmp_path: Path, monkeypatch: MonkeyPatch) -> None:
    database_url = f"sqlite+pysqlite:///{tmp_path / 'downgrade.db'}"
    monkeypatch.setenv("BACKEND_DATABASE_URL", database_url)
    reset_settings_cache()
    reset_engine_cache()
    config = make_alembic_config(database_url)

    command.upgrade(config, "head")
    command.downgrade(config, "base")

    engine = create_engine(database_url)
    with engine.connect() as connection:
        tables = inspect(connection).get_table_names()

    assert "organizations" not in tables
