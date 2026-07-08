from __future__ import annotations

from pathlib import Path

import pytest
from alembic.config import Config
from pytest import MonkeyPatch
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session, sessionmaker

from alembic import command
from app.core.config import reset_settings_cache
from app.db.commands import reset_database, seed_database
from app.db.models import AlertRule, Camera, EdgeDevice, Event, Organization, User, Zone
from app.db.session import reset_engine_cache


def make_alembic_config(database_url: str) -> Config:
    config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    config.set_main_option("script_location", str(Path(__file__).resolve().parents[1] / "alembic"))
    config.set_main_option("sqlalchemy.url", database_url)
    return config


def test_seed_command(tmp_path: Path, monkeypatch: MonkeyPatch) -> None:
    database_url = f"sqlite+pysqlite:///{tmp_path / 'seed.db'}"
    monkeypatch.setenv("BACKEND_DATABASE_URL", database_url)
    monkeypatch.setenv("BACKEND_SEED_OWNER_EMAIL", "owner@demo.visionguard.local")
    monkeypatch.delenv("BACKEND_SEED_OWNER_PASSWORD", raising=False)
    reset_settings_cache()
    reset_engine_cache()
    command.upgrade(make_alembic_config(database_url), "head")

    result = seed_database()

    engine = create_engine(database_url)
    session: Session = sessionmaker(bind=engine, expire_on_commit=False)()
    try:
        assert session.scalar(select(Organization)) is not None
        assert session.scalar(select(User)) is not None
        assert session.scalar(select(EdgeDevice)) is not None
        assert session.scalar(select(func.count()).select_from(Camera)) == 2
        assert session.scalar(select(func.count()).select_from(Zone)) == 2
        assert (session.scalar(select(func.count()).select_from(Event)) or 0) >= 3
        assert session.scalar(select(AlertRule)) is not None
        assert result.owner_email == "owner@demo.visionguard.local"
        assert result.owner_password
    finally:
        session.close()


def test_reset_command_restricted_to_development(tmp_path: Path, monkeypatch: MonkeyPatch) -> None:
    database_url = f"sqlite+pysqlite:///{tmp_path / 'reset.db'}"
    monkeypatch.setenv("BACKEND_DATABASE_URL", database_url)
    monkeypatch.setenv("VISIONGUARD_ENV", "production")
    reset_settings_cache()
    reset_engine_cache()

    with pytest.raises(RuntimeError):
        reset_database(force=True)
