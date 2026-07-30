from __future__ import annotations

import os
import uuid
from pathlib import Path

import pytest
from alembic.config import Config
from sqlalchemy import Connection, create_engine, inspect, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import IntegrityError

from alembic import command

POSTGRES_ACCEPTANCE_URL_ENV = "VISIONOS_POSTGRES_ACCEPTANCE_URL"
PRE_V2_REVISION = "20260727_01"
HEAD_REVISION = "20260729_03"
ACCEPTANCE_DATABASE_NAME = "visionos_gate1_acceptance"


def _alembic_config(database_url: str) -> Config:
    backend_root = Path(__file__).resolve().parents[1]
    config = Config(str(backend_root / "alembic.ini"))
    config.set_main_option("script_location", str(backend_root / "alembic"))
    config.set_main_option("sqlalchemy.url", database_url)
    return config


def _required_postgresql_url() -> str:
    database_url = os.getenv(POSTGRES_ACCEPTANCE_URL_ENV)
    if database_url is None:
        pytest.skip(
            f"set {POSTGRES_ACCEPTANCE_URL_ENV} to an isolated PostgreSQL database "
            "to run destructive migration acceptance"
        )
    if not database_url.startswith("postgresql+psycopg://"):
        pytest.fail("PostgreSQL migration acceptance cannot run against a substitute database")
    if make_url(database_url).database != ACCEPTANCE_DATABASE_NAME:
        pytest.fail(
            "PostgreSQL migration acceptance requires the explicitly named disposable "
            f"{ACCEPTANCE_DATABASE_NAME!r} database"
        )
    return database_url


def _reset_isolated_schema(database_url: str) -> None:
    engine = create_engine(database_url)
    with engine.begin() as connection:
        connection.execute(text("DROP SCHEMA public CASCADE"))
        connection.execute(text("CREATE SCHEMA public"))
    engine.dispose()


def _assert_integrity_error(
    connection: Connection,
    statement: str,
    parameters: dict[str, object],
    expected_constraint: str,
) -> None:
    savepoint = connection.begin_nested()
    with pytest.raises(IntegrityError) as error:
        connection.execute(text(statement), parameters)
    savepoint.rollback()
    assert expected_constraint in str(error.value.orig)


def _seed_representative_pre_v2_records(
    connection: Connection,
) -> dict[str, uuid.UUID]:
    ids = {
        "organization": uuid.uuid4(),
        "user": uuid.uuid4(),
        "site": uuid.uuid4(),
        "edge_device": uuid.uuid4(),
        "camera": uuid.uuid4(),
        "zone": uuid.uuid4(),
        "event": uuid.uuid4(),
        "alert_rule": uuid.uuid4(),
    }
    connection.execute(
        text(
            """
            INSERT INTO organizations (
                id, name, slug, email, country, timezone, plan,
                subscription_status, camera_limit
            ) VALUES (
                :id, 'Gate 1 Existing Tenant', :slug, :email, 'IN',
                'Asia/Calcutta', 'pilot', 'active', 5
            )
            """
        ),
        {
            "id": ids["organization"],
            "slug": f"gate-1-{ids['organization'].hex[:12]}",
            "email": f"gate-1-{ids['organization'].hex[:12]}@example.invalid",
        },
    )
    connection.execute(
        text(
            """
            INSERT INTO users (
                id, organization_id, email, password_hash, first_name,
                last_name, role, status
            ) VALUES (
                :id, :organization_id, :email, 'not-a-real-password-hash',
                'Gate', 'Owner', 'owner', 'active'
            )
            """
        ),
        {
            "id": ids["user"],
            "organization_id": ids["organization"],
            "email": f"owner-{ids['user'].hex[:12]}@example.invalid",
        },
    )
    connection.execute(
        text(
            """
            INSERT INTO sites (id, organization_id, name, created_by_user_id)
            VALUES (:id, :organization_id, 'Existing Site', :user_id)
            """
        ),
        {
            "id": ids["site"],
            "organization_id": ids["organization"],
            "user_id": ids["user"],
        },
    )
    connection.execute(
        text(
            """
            INSERT INTO edge_devices (
                id, organization_id, name, device_identifier,
                pairing_status, status
            ) VALUES (
                :id, :organization_id, 'Existing Edge',
                :device_identifier, 'paired', 'online'
            )
            """
        ),
        {
            "id": ids["edge_device"],
            "organization_id": ids["organization"],
            "device_identifier": f"gate-1-{ids['edge_device'].hex}",
        },
    )
    connection.execute(
        text(
            """
            INSERT INTO cameras (
                id, organization_id, edge_device_id, site_id,
                created_by_user_id, name, status
            ) VALUES (
                :id, :organization_id, :edge_device_id, :site_id,
                :user_id, 'Existing Camera', 'online'
            )
            """
        ),
        {
            "id": ids["camera"],
            "organization_id": ids["organization"],
            "edge_device_id": ids["edge_device"],
            "site_id": ids["site"],
            "user_id": ids["user"],
        },
    )
    connection.execute(
        text(
            """
            INSERT INTO zones (
                id, organization_id, camera_id, name, zone_type,
                normalized_polygon, intrusion_enabled, crowd_enabled
            ) VALUES (
                :id, :organization_id, :camera_id, 'Existing Zone', 'generic',
                CAST(:polygon AS jsonb), false, false
            )
            """
        ),
        {
            "id": ids["zone"],
            "organization_id": ids["organization"],
            "camera_id": ids["camera"],
            "polygon": "[[0.1,0.1],[0.9,0.1],[0.9,0.9]]",
        },
    )
    connection.execute(
        text(
            """
            INSERT INTO events (
                id, organization_id, camera_id, zone_id, edge_device_id,
                edge_event_id, event_type, severity, confidence, status,
                occurred_at, created_at
            ) VALUES (
                :id, :organization_id, :camera_id, :zone_id, :edge_device_id,
                :edge_event_id, 'person', 'low', 0.75, 'new',
                now(), now()
            )
            """
        ),
        {
            "id": ids["event"],
            "organization_id": ids["organization"],
            "camera_id": ids["camera"],
            "zone_id": ids["zone"],
            "edge_device_id": ids["edge_device"],
            "edge_event_id": f"gate-1-{ids['event'].hex}",
        },
    )
    connection.execute(
        text(
            """
            INSERT INTO alert_rules (
                id, organization_id, name, event_type, cooldown_seconds,
                enabled, channel_in_app, channel_email, created_by_user_id
            ) VALUES (
                :id, :organization_id, 'Existing Person Rule', 'person', 30,
                true, true, false, :user_id
            )
            """
        ),
        {
            "id": ids["alert_rule"],
            "organization_id": ids["organization"],
            "user_id": ids["user"],
        },
    )
    return ids


def _assert_existing_records_and_ownership(
    connection: Connection,
    ids: dict[str, uuid.UUID],
) -> None:
    organization_id = connection.execute(
        text("SELECT id FROM organizations WHERE id = :organization_id"),
        {"organization_id": ids["organization"]},
    ).scalar_one()
    assert organization_id == ids["organization"]

    for table_name, key in (
        ("users", "user"),
        ("sites", "site"),
        ("edge_devices", "edge_device"),
        ("cameras", "camera"),
        ("zones", "zone"),
        ("events", "event"),
        ("alert_rules", "alert_rule"),
    ):
        owner = connection.execute(
            text(
                f"SELECT organization_id FROM {table_name} "  # noqa: S608
                "WHERE id = :record_id"
            ),
            {"record_id": ids[key]},
        ).scalar_one()
        assert owner == ids["organization"]


def test_postgresql_v2_gate1_migration_acceptance(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    database_url = _required_postgresql_url()
    monkeypatch.setenv("BACKEND_DATABASE_URL", database_url)
    config = _alembic_config(database_url)

    _reset_isolated_schema(database_url)
    command.upgrade(config, "head")

    engine = create_engine(database_url)
    with engine.connect() as connection:
        assert connection.execute(text("SHOW server_version")).scalar_one().startswith("16.")
        assert (
            connection.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
            == HEAD_REVISION
        )
    engine.dispose()

    command.downgrade(config, PRE_V2_REVISION)
    engine = create_engine(database_url)
    with engine.begin() as connection:
        ids = _seed_representative_pre_v2_records(connection)
    engine.dispose()

    command.upgrade(config, "head")
    engine = create_engine(database_url)
    with engine.begin() as connection:
        _assert_existing_records_and_ownership(connection, ids)
        inspector = inspect(connection)
        assert (
            connection.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
            == HEAD_REVISION
        )
        assert {
            "ix_buildings_organization_site",
            "uq_buildings_site_name",
        } <= {index["name"] for index in inspector.get_indexes("buildings")}
        assert "fk_buildings_site_id_sites" in {
            foreign_key["name"] for foreign_key in inspector.get_foreign_keys("buildings")
        }
        recording_policy_checks = inspector.get_check_constraints("recording_policies")
        retention_constraint = next(
            constraint
            for constraint in recording_policy_checks
            if "retention_days > 0" in constraint["sqltext"]
        )
        clip_export_job_checks = [
            constraint["sqltext"]
            for constraint in inspector.get_check_constraints("clip_export_jobs")
        ]
        assert any(
            "'queued'" in sqltext and "'completed'" in sqltext for sqltext in clip_export_job_checks
        )
        assert any(
            "output_clip_id IS NOT NULL" in sqltext and "completed_at IS NOT NULL" in sqltext
            for sqltext in clip_export_job_checks
        )
        assert any(
            "failure_code IS NOT NULL" in sqltext and "failed_at IS NOT NULL" in sqltext
            for sqltext in clip_export_job_checks
        )
        assert any("cancelled_at IS NOT NULL" in sqltext for sqltext in clip_export_job_checks)
        incident_evidence_checks = inspector.get_check_constraints("incident_evidence")
        evidence_reference_constraint = next(
            constraint
            for constraint in incident_evidence_checks
            if constraint["name"] == "ck_incident_evidence_incident_evidence_reference_matches_type"
        )
        retention_constraint_name = retention_constraint["name"]
        evidence_reference_constraint_name = evidence_reference_constraint["name"]
        assert retention_constraint_name is not None
        assert evidence_reference_constraint_name is not None

        building_id = uuid.uuid4()
        connection.execute(
            text(
                """
                INSERT INTO buildings (
                    id, organization_id, site_id, created_by_user_id, name
                ) VALUES (
                    :id, :organization_id, :site_id, :user_id, 'Main Building'
                )
                """
            ),
            {
                "id": building_id,
                "organization_id": ids["organization"],
                "site_id": ids["site"],
                "user_id": ids["user"],
            },
        )
        _assert_integrity_error(
            connection,
            """
            INSERT INTO buildings (
                id, organization_id, site_id, created_by_user_id, name
            ) VALUES (
                :id, :organization_id, :site_id, :user_id, 'Invalid Building'
            )
            """,
            {
                "id": uuid.uuid4(),
                "organization_id": ids["organization"],
                "site_id": uuid.uuid4(),
                "user_id": ids["user"],
            },
            "fk_buildings_site_id_sites",
        )
        _assert_integrity_error(
            connection,
            """
            INSERT INTO buildings (
                id, organization_id, site_id, created_by_user_id, name
            ) VALUES (
                :id, :organization_id, :site_id, :user_id, 'Main Building'
            )
            """,
            {
                "id": uuid.uuid4(),
                "organization_id": ids["organization"],
                "site_id": ids["site"],
                "user_id": ids["user"],
            },
            "uq_buildings_site_name",
        )
        _assert_integrity_error(
            connection,
            """
            INSERT INTO recording_policies (
                id, organization_id, site_id, created_by_user_id,
                name, retention_days
            ) VALUES (
                :id, :organization_id, :site_id, :user_id,
                'Invalid Retention', 0
            )
            """,
            {
                "id": uuid.uuid4(),
                "organization_id": ids["organization"],
                "site_id": ids["site"],
                "user_id": ids["user"],
            },
            retention_constraint_name,
        )

        recording_columns = {
            column["name"] for column in inspector.get_columns("recording_segments")
        }
        assert {
            "site_id",
            "duration_ms",
            "codec",
            "container",
            "width",
            "height",
            "edge_locator",
        } <= recording_columns
        recording_segment_id = uuid.uuid4()
        connection.execute(
            text(
                """
                INSERT INTO recording_segments (
                    id, organization_id, site_id, edge_device_id, camera_id,
                    edge_segment_id, started_at, ended_at, duration_ms,
                    codec, container, width, height, byte_size,
                    checksum_sha256, edge_locator, expires_at
                ) VALUES (
                    :id, :organization_id, :site_id, :edge_device_id, :camera_id,
                    'pg-segment-0001', '2026-07-29T12:00:00Z',
                    '2026-07-29T12:00:04Z', 4000, 'h264', 'mp4', 320, 240,
                    4096, :checksum, 'pg-segment-0001', '2026-08-29T12:00:04Z'
                )
                """
            ),
            {
                "id": recording_segment_id,
                "organization_id": ids["organization"],
                "site_id": ids["site"],
                "edge_device_id": ids["edge_device"],
                "camera_id": ids["camera"],
                "checksum": "a" * 64,
            },
        )
        _assert_integrity_error(
            connection,
            """
            INSERT INTO recording_segments (
                id, organization_id, site_id, edge_device_id, camera_id,
                edge_segment_id, started_at, ended_at, duration_ms,
                codec, container, width, height, byte_size,
                checksum_sha256, edge_locator, expires_at
            ) VALUES (
                :id, :organization_id, :site_id, :edge_device_id, :camera_id,
                'pg-segment-0002', '2026-07-29T12:00:05Z',
                '2026-07-29T12:00:09Z', 4000, 'h264', 'mp4', 320, 240,
                4096, :checksum, 'pg-segment-0001', '2026-08-29T12:00:09Z'
            )
            """,
            {
                "id": uuid.uuid4(),
                "organization_id": ids["organization"],
                "site_id": ids["site"],
                "edge_device_id": ids["edge_device"],
                "camera_id": ids["camera"],
                "checksum": "b" * 64,
            },
            "uq_recording_segments_edge_locator",
        )
        _assert_integrity_error(
            connection,
            """
            INSERT INTO recording_segments (
                id, organization_id, site_id, edge_device_id, camera_id,
                edge_segment_id, started_at, ended_at, duration_ms,
                codec, container, width, height, byte_size,
                checksum_sha256, edge_locator, expires_at
            ) VALUES (
                :id, :organization_id, :site_id, :edge_device_id, :camera_id,
                'pg-segment-invalid', '2026-07-29T12:00:10Z',
                '2026-07-29T12:00:14Z', 0, 'h264', 'mp4', 320, 240,
                4096, :checksum, 'pg-segment-invalid', '2026-08-29T12:00:14Z'
            )
            """,
            {
                "id": uuid.uuid4(),
                "organization_id": ids["organization"],
                "site_id": ids["site"],
                "edge_device_id": ids["edge_device"],
                "camera_id": ids["camera"],
                "checksum": "c" * 64,
            },
            "ck_recording_segments_recording_segment_duration",
        )

        incident_id = uuid.uuid4()
        connection.execute(
            text(
                """
                INSERT INTO incidents (
                    id, organization_id, site_id, created_by_user_id, title
                ) VALUES (
                    :id, :organization_id, :site_id, :user_id,
                    'Gate 1 Constraint Check'
                )
                """
            ),
            {
                "id": incident_id,
                "organization_id": ids["organization"],
                "site_id": ids["site"],
                "user_id": ids["user"],
            },
        )
        _assert_integrity_error(
            connection,
            """
            INSERT INTO incident_evidence (
                id, organization_id, incident_id, added_by_user_id,
                evidence_type, note
            ) VALUES (
                :id, :organization_id, :incident_id, :user_id,
                'event', 'Missing required event reference'
            )
            """,
            {
                "id": uuid.uuid4(),
                "organization_id": ids["organization"],
                "incident_id": incident_id,
                "user_id": ids["user"],
            },
            evidence_reference_constraint_name,
        )
    engine.dispose()

    command.downgrade(config, PRE_V2_REVISION)
    engine = create_engine(database_url)
    with engine.connect() as connection:
        _assert_existing_records_and_ownership(connection, ids)
        assert "buildings" not in inspect(connection).get_table_names()
    engine.dispose()

    command.upgrade(config, "head")
    engine = create_engine(database_url)
    with engine.connect() as connection:
        _assert_existing_records_and_ownership(connection, ids)
        assert (
            connection.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
            == HEAD_REVISION
        )
    engine.dispose()
