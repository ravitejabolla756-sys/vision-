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
    assert "staff_invitations" in tables
    assert "edge_pairing_codes" in tables
    assert "camera_health_reports" in tables
    assert "events" in tables
    assert "event_actions" in tables
    assert "notification_evaluations" in tables
    assert "notification_deliveries" in tables
    assert "metric_buckets" in tables
    assert "metric_daily_rollups" in tables
    assert "sites" in tables
    assert "model_registry_entries" in tables
    assert "model_release_transitions" in tables
    assert "model_deployment_assignments" in tables
    assert "model_performance_reports" in tables
    assert "event_feedback" in tables
    assert "pilot_workspaces" in tables
    assert "pilot_cameras" in tables
    assert "pilot_operators" in tables
    assert "pilot_operator_activity" in tables
    assert "pilot_missed_event_feedback" in tables
    assert "edge_heartbeat_samples" in tables
    assert "demo_sessions" in tables
    event_columns = {column["name"] for column in inspect(engine).get_columns("events")}
    camera_columns = {column["name"] for column in inspect(engine).get_columns("cameras")}
    assert {
        "site_id",
        "people_intelligence_config",
        "vehicle_intelligence_config",
    } <= camera_columns
    assert {"data_origin", "demo_session_id"} <= event_columns
    assert current_revision == "20260726_04"


def test_alembic_downgrade_and_reupgrade_task1(tmp_path: Path, monkeypatch: MonkeyPatch) -> None:
    database_url = f"sqlite+pysqlite:///{tmp_path / 'task1-cycle.db'}"
    monkeypatch.setenv("BACKEND_DATABASE_URL", database_url)
    reset_settings_cache()
    reset_engine_cache()
    config = make_alembic_config(database_url)

    command.upgrade(config, "head")
    command.downgrade(config, "20250706_01")

    engine = create_engine(database_url)
    with engine.connect() as connection:
        tables_after_downgrade = inspect(connection).get_table_names()
        columns_after_downgrade = {
            column["name"] for column in inspect(connection).get_columns("organizations")
        }
        user_columns_after_downgrade = {
            column["name"] for column in inspect(connection).get_columns("users")
        }
    assert "staff_invitations" not in tables_after_downgrade
    assert "address" not in columns_after_downgrade
    assert "session_version" not in user_columns_after_downgrade
    engine.dispose()

    command.upgrade(config, "head")
    engine = create_engine(database_url)
    with engine.connect() as connection:
        current_revision = connection.execute(
            text("SELECT version_num FROM alembic_version")
        ).scalar_one()
        tables_after_upgrade = inspect(connection).get_table_names()
        user_columns_after_upgrade = {
            column["name"] for column in inspect(connection).get_columns("users")
        }

    assert current_revision == "20260726_04"
    assert "staff_invitations" in tables_after_upgrade
    assert "edge_pairing_codes" in tables_after_upgrade
    assert "camera_health_reports" in tables_after_upgrade
    assert "event_actions" in tables_after_upgrade
    assert "notification_evaluations" in tables_after_upgrade
    assert "metric_buckets" in tables_after_upgrade
    assert "session_version" in user_columns_after_upgrade
    engine.dispose()


def test_alembic_downgrade_and_reupgrade_task2(tmp_path: Path, monkeypatch: MonkeyPatch) -> None:
    database_url = f"sqlite+pysqlite:///{tmp_path / 'task2-cycle.db'}"
    monkeypatch.setenv("BACKEND_DATABASE_URL", database_url)
    reset_settings_cache()
    reset_engine_cache()
    config = make_alembic_config(database_url)

    command.upgrade(config, "head")
    command.downgrade(config, "20250713_02")

    engine = create_engine(database_url)
    with engine.connect() as connection:
        inspector = inspect(connection)
        tables = inspector.get_table_names()
        edge_columns = {column["name"] for column in inspector.get_columns("edge_devices")}
    assert "edge_pairing_codes" not in tables
    assert "credential_version" not in edge_columns
    assert "revoked_at" not in edge_columns
    engine.dispose()

    command.upgrade(config, "head")
    engine = create_engine(database_url)
    with engine.connect() as connection:
        inspector = inspect(connection)
        current_revision = connection.execute(
            text("SELECT version_num FROM alembic_version")
        ).scalar_one()
        tables = inspector.get_table_names()
        edge_columns = {column["name"] for column in inspector.get_columns("edge_devices")}

    assert current_revision == "20260726_04"
    assert "edge_pairing_codes" in tables
    assert "notification_deliveries" in tables
    assert "metric_daily_rollups" in tables
    assert {
        "credential_version",
        "platform",
        "hostname",
        "revoked_at",
        "config_revision",
    } <= edge_columns
    engine.dispose()


def test_alembic_downgrade_and_reupgrade_task3(tmp_path: Path, monkeypatch: MonkeyPatch) -> None:
    database_url = f"sqlite+pysqlite:///{tmp_path / 'task3-cycle.db'}"
    monkeypatch.setenv("BACKEND_DATABASE_URL", database_url)
    reset_settings_cache()
    reset_engine_cache()
    config = make_alembic_config(database_url)

    command.upgrade(config, "head")
    command.downgrade(config, "20250713_03")

    engine = create_engine(database_url)
    with engine.connect() as connection:
        inspector = inspect(connection)
        tables = inspector.get_table_names()
        edge_columns = {column["name"] for column in inspector.get_columns("edge_devices")}
    assert "camera_health_reports" not in tables
    assert "config_revision" not in edge_columns
    engine.dispose()

    command.upgrade(config, "head")
    engine = create_engine(database_url)
    with engine.connect() as connection:
        inspector = inspect(connection)
        current_revision = connection.execute(
            text("SELECT version_num FROM alembic_version")
        ).scalar_one()
        tables = inspector.get_table_names()
        camera_columns = {column["name"] for column in inspector.get_columns("cameras")}

    assert current_revision == "20260726_04"
    assert "camera_health_reports" in tables
    assert "event_actions" in tables
    assert "notification_evaluations" in tables
    assert "metric_buckets" in tables
    assert {
        "enabled",
        "last_health_report_at",
        "latest_latency_ms",
        "deactivated_at",
    } <= camera_columns
    engine.dispose()


def test_alembic_downgrade_and_reupgrade_task4(tmp_path: Path, monkeypatch: MonkeyPatch) -> None:
    database_url = f"sqlite+pysqlite:///{tmp_path / 'task4-cycle.db'}"
    monkeypatch.setenv("BACKEND_DATABASE_URL", database_url)
    reset_settings_cache()
    reset_engine_cache()
    config = make_alembic_config(database_url)

    command.upgrade(config, "head")
    command.downgrade(config, "20250713_04")

    engine = create_engine(database_url)
    with engine.connect() as connection:
        inspector = inspect(connection)
        tables = inspector.get_table_names()
        event_columns = {column["name"] for column in inspector.get_columns("events")}
    assert "event_actions" not in tables
    assert "edge_device_id" not in event_columns
    assert "person_count" not in event_columns
    engine.dispose()

    command.upgrade(config, "head")
    engine = create_engine(database_url)
    with engine.connect() as connection:
        inspector = inspect(connection)
        current_revision = connection.execute(
            text("SELECT version_num FROM alembic_version")
        ).scalar_one()
        tables = inspector.get_table_names()
        event_columns = {column["name"] for column in inspector.get_columns("events")}
        media_columns = {column["name"] for column in inspector.get_columns("event_media")}

    assert current_revision == "20260726_04"
    assert "event_actions" in tables
    assert "notification_deliveries" in tables
    assert "metric_buckets" in tables
    assert {"edge_device_id", "edge_detected_at", "person_count"} <= event_columns
    assert {
        "organization_id",
        "content_type",
        "expected_size_bytes",
        "upload_status",
        "retention_expires_at",
    } <= media_columns
    engine.dispose()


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
