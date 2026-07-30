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
    assert "buildings" in tables
    assert "floors" in tables
    assert "areas" in tables
    assert "recording_policies" in tables
    assert "recording_segments" in tables
    assert "clips" in tables
    assert "clip_share_links" in tables
    assert "search_jobs" in tables
    assert "search_results" in tables
    assert "monitoring_agents" in tables
    assert "monitoring_agent_versions" in tables
    assert "monitoring_agent_assignments" in tables
    assert "incidents" in tables
    assert "incident_evidence" in tables
    assert "runtime_telemetry_samples" in tables
    assert "clip_export_jobs" in tables
    assert "monitoring_agent_deployments" in tables
    assert "recording_gaps" in tables
    assert "recording_playback_jobs" in tables
    assert "recording_thumbnails" in tables
    assert "evidence_archives" in tables
    event_columns = {column["name"] for column in inspect(engine).get_columns("events")}
    camera_columns = {column["name"] for column in inspect(engine).get_columns("cameras")}
    building_columns = {column["name"] for column in inspect(engine).get_columns("buildings")}
    floor_columns = {column["name"] for column in inspect(engine).get_columns("floors")}
    area_columns = {column["name"] for column in inspect(engine).get_columns("areas")}
    incident_evidence_columns = {
        column["name"] for column in inspect(engine).get_columns("incident_evidence")
    }
    search_job_columns = {column["name"] for column in inspect(engine).get_columns("search_jobs")}
    recording_segment_columns = {
        column["name"] for column in inspect(engine).get_columns("recording_segments")
    }
    search_result_checks = {
        constraint["name"] for constraint in inspect(engine).get_check_constraints("search_results")
    }
    incident_evidence_checks = {
        constraint["name"]
        for constraint in inspect(engine).get_check_constraints("incident_evidence")
    }
    assignment_checks = {
        constraint["name"]
        for constraint in inspect(engine).get_check_constraints("monitoring_agent_assignments")
    }
    clip_share_checks = {
        constraint["name"]
        for constraint in inspect(engine).get_check_constraints("clip_share_links")
    }
    assert {
        "site_id",
        "people_intelligence_config",
        "vehicle_intelligence_config",
        "object_counting_config",
    } <= camera_columns
    assert {"data_origin", "demo_session_id"} <= event_columns
    assert {"created_by_user_id"} <= building_columns
    assert {"created_by_user_id"} <= floor_columns
    assert {"created_by_user_id"} <= area_columns
    assert {"event_media_id"} <= incident_evidence_columns
    assert {"failed_at"} <= search_job_columns
    assert {
        "site_id",
        "duration_ms",
        "codec",
        "container",
        "width",
        "height",
        "edge_locator",
    } <= recording_segment_columns
    assert "ck_search_results_search_result_reference_matches_kind" in search_result_checks
    assert (
        "ck_incident_evidence_incident_evidence_reference_matches_type" in incident_evidence_checks
    )
    assert (
        "ck_monitoring_agent_assignments_monitoring_agent_assignment_zone_requires_camera"
        in assignment_checks
    )
    assert "ck_clip_share_links_clip_share_link_future_expiry" in clip_share_checks
    assert current_revision == "20260730_01"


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

    assert current_revision == "20260730_01"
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

    assert current_revision == "20260730_01"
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

    assert current_revision == "20260730_01"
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

    assert current_revision == "20260730_01"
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


def test_v2_gate1_completion_migration_cycle(tmp_path: Path, monkeypatch: MonkeyPatch) -> None:
    database_url = f"sqlite+pysqlite:///{tmp_path / 'v2-gate1-completion-cycle.db'}"
    monkeypatch.setenv("BACKEND_DATABASE_URL", database_url)
    reset_settings_cache()
    reset_engine_cache()
    config = make_alembic_config(database_url)

    command.upgrade(config, "head")
    command.downgrade(config, "20260729_01")

    engine = create_engine(database_url)
    with engine.connect() as connection:
        inspector = inspect(connection)
        tables = inspector.get_table_names()
        building_columns = {column["name"] for column in inspector.get_columns("buildings")}
        incident_columns = {column["name"] for column in inspector.get_columns("incident_evidence")}
        search_job_columns = {column["name"] for column in inspector.get_columns("search_jobs")}
        current_revision = connection.execute(
            text("SELECT version_num FROM alembic_version")
        ).scalar_one()

    assert current_revision == "20260729_01"
    assert "clip_export_jobs" not in tables
    assert "monitoring_agent_deployments" not in tables
    assert "created_by_user_id" not in building_columns
    assert "event_media_id" not in incident_columns
    assert "failed_at" not in search_job_columns
    engine.dispose()

    command.upgrade(config, "head")
    engine = create_engine(database_url)
    with engine.connect() as connection:
        inspector = inspect(connection)
        tables = inspector.get_table_names()
        current_revision = connection.execute(
            text("SELECT version_num FROM alembic_version")
        ).scalar_one()
        incident_columns = {column["name"] for column in inspector.get_columns("incident_evidence")}

    assert current_revision == "20260730_01"
    assert "clip_export_jobs" in tables
    assert "monitoring_agent_deployments" in tables
    assert "recording_gaps" in tables
    assert "recording_playback_jobs" in tables
    assert "recording_thumbnails" in tables
    assert "evidence_archives" in tables
    assert "event_media_id" in incident_columns
    assert "recording_playback_jobs" in tables
    assert "recording_thumbnails" in tables
    assert "evidence_archives" in tables
    engine.dispose()
