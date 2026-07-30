"""Complete Vision OS v2 Gate 1 platform contracts.

Revision ID: 20260729_02
Revises: 20260729_01
Create Date: 2026-07-29 18:00:00
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "20260729_02"
down_revision = "20260729_01"
branch_labels = None
depends_on = None


def _id() -> sa.Column[object]:
    return sa.Column("id", sa.Uuid(), nullable=False)


def _org() -> sa.Column[object]:
    return sa.Column("organization_id", sa.Uuid(), nullable=False)


def _times() -> tuple[sa.Column[object], sa.Column[object]]:
    return (
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    )


def _org_fk() -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE")


def upgrade() -> None:
    for table_name in ("buildings", "floors", "areas"):
        with op.batch_alter_table(table_name) as batch_op:
            batch_op.add_column(sa.Column("created_by_user_id", sa.Uuid()))
            batch_op.create_foreign_key(
                op.f(f"fk_{table_name}_created_by_user_id_users"),
                "users",
                ["created_by_user_id"],
                ["id"],
                ondelete="SET NULL",
            )

    op.add_column("search_jobs", sa.Column("failed_at", sa.DateTime(timezone=True)))

    with op.batch_alter_table("clip_share_links") as batch_op:
        batch_op.create_check_constraint(
            op.f("ck_clip_share_links_clip_share_link_future_expiry"),
            "expires_at > created_at",
        )

    with op.batch_alter_table("monitoring_agent_assignments") as batch_op:
        batch_op.create_check_constraint(
            op.f(
                "ck_monitoring_agent_assignments_monitoring_agent_assignment_zone_requires_camera"
            ),
            "zone_id IS NULL OR camera_id IS NOT NULL",
        )

    with op.batch_alter_table("search_results") as batch_op:
        batch_op.drop_constraint(
            "ck_search_results_search_result_evidence_kind",
            type_="check",
        )
        batch_op.create_check_constraint(
            op.f("ck_search_results_search_result_reference_matches_kind"),
            "(evidence_kind = 'event' AND event_id IS NOT NULL "
            "AND clip_id IS NULL AND recording_segment_id IS NULL) OR "
            "(evidence_kind = 'clip' AND event_id IS NULL "
            "AND clip_id IS NOT NULL AND recording_segment_id IS NULL) OR "
            "(evidence_kind = 'recording_segment' AND event_id IS NULL "
            "AND clip_id IS NULL AND recording_segment_id IS NOT NULL)",
        )

    with op.batch_alter_table("incident_evidence") as batch_op:
        batch_op.add_column(sa.Column("event_media_id", sa.Uuid()))
        batch_op.create_foreign_key(
            op.f("fk_incident_evidence_event_media_id_event_media"),
            "event_media",
            ["event_media_id"],
            ["id"],
            ondelete="SET NULL",
        )
        batch_op.drop_constraint(
            "ck_incident_evidence_incident_evidence_reference",
            type_="check",
        )
        batch_op.create_check_constraint(
            op.f("ck_incident_evidence_incident_evidence_reference_matches_type"),
            "(evidence_type = 'event' AND event_id IS NOT NULL AND clip_id IS NULL "
            "AND search_result_id IS NULL AND event_media_id IS NULL) OR "
            "(evidence_type = 'clip' AND event_id IS NULL AND clip_id IS NOT NULL "
            "AND search_result_id IS NULL AND event_media_id IS NULL) OR "
            "(evidence_type = 'search_result' AND event_id IS NULL AND clip_id IS NULL "
            "AND search_result_id IS NOT NULL AND event_media_id IS NULL) OR "
            "(evidence_type IN ('snapshot', 'file') AND event_id IS NULL AND clip_id IS NULL "
            "AND search_result_id IS NULL AND event_media_id IS NOT NULL)",
        )
    op.create_table(
        "clip_export_jobs",
        _org(),
        sa.Column("site_id", sa.Uuid(), nullable=False),
        sa.Column("edge_device_id", sa.Uuid(), nullable=False),
        sa.Column("camera_id", sa.Uuid(), nullable=False),
        sa.Column("requested_by_user_id", sa.Uuid(), nullable=False),
        sa.Column("idempotency_key", sa.String(128), nullable=False),
        sa.Column("title", sa.String(255)),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(32), server_default="queued", nullable=False),
        sa.Column("output_clip_id", sa.Uuid()),
        sa.Column("failure_code", sa.String(100)),
        sa.Column("processing_started_at", sa.DateTime(timezone=True)),
        sa.Column("completed_at", sa.DateTime(timezone=True)),
        sa.Column("failed_at", sa.DateTime(timezone=True)),
        sa.Column("cancelled_at", sa.DateTime(timezone=True)),
        sa.Column("expires_at", sa.DateTime(timezone=True)),
        _id(),
        *_times(),
        sa.CheckConstraint(
            "ended_at > started_at",
            name="ck_clip_export_jobs_clip_export_job_time_range",
        ),
        sa.CheckConstraint(
            "status IN ('queued', 'running', 'completed', 'failed', 'cancelled', 'expired')",
            name="ck_clip_export_jobs_clip_export_job_status",
        ),
        sa.CheckConstraint(
            "failure_code IS NULL OR failure_code IN "
            "('edge_offline', 'source_unavailable', 'insufficient_recording', 'export_failed')",
            name="ck_clip_export_jobs_clip_export_job_failure_code",
        ),
        sa.CheckConstraint(
            "(status = 'completed' AND output_clip_id IS NOT NULL AND completed_at IS NOT NULL) "
            "OR (status != 'completed' AND output_clip_id IS NULL)",
            name="ck_clip_export_jobs_clip_export_job_completed_output",
        ),
        sa.CheckConstraint(
            "(status = 'failed' AND failure_code IS NOT NULL AND failed_at IS NOT NULL) "
            "OR (status != 'failed' AND failure_code IS NULL AND failed_at IS NULL)",
            name="ck_clip_export_jobs_clip_export_job_failure_state",
        ),
        sa.CheckConstraint(
            "(status = 'cancelled' AND cancelled_at IS NOT NULL) "
            "OR (status != 'cancelled' AND cancelled_at IS NULL)",
            name="ck_clip_export_jobs_clip_export_job_cancelled_state",
        ),
        sa.CheckConstraint(
            "expires_at IS NULL OR expires_at > created_at",
            name="ck_clip_export_jobs_clip_export_job_future_expiry",
        ),
        _org_fk(),
        sa.ForeignKeyConstraint(["site_id"], ["sites.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["edge_device_id"], ["edge_devices.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["camera_id"], ["cameras.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["requested_by_user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["output_clip_id"], ["clips.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "organization_id",
            "idempotency_key",
            name="uq_clip_export_jobs_organization_idempotency",
        ),
    )
    op.create_index(
        "ix_clip_export_jobs_organization_status_created",
        "clip_export_jobs",
        ["organization_id", "status", "created_at"],
    )
    op.create_index(
        "ix_clip_export_jobs_camera_created",
        "clip_export_jobs",
        ["camera_id", "created_at"],
    )
    op.create_index(
        "ix_clip_export_jobs_edge_status",
        "clip_export_jobs",
        ["edge_device_id", "status"],
    )
    op.create_table(
        "monitoring_agent_deployments",
        _org(),
        sa.Column("site_id", sa.Uuid(), nullable=False),
        sa.Column("edge_device_id", sa.Uuid(), nullable=False),
        sa.Column("camera_id", sa.Uuid(), nullable=False),
        sa.Column("agent_version_id", sa.Uuid(), nullable=False),
        sa.Column("deployed_by_user_id", sa.Uuid(), nullable=False),
        sa.Column("config_sha256", sa.String(64), nullable=False),
        sa.Column("status", sa.String(32), server_default="queued", nullable=False),
        sa.Column("failure_code", sa.String(100)),
        sa.Column("deployment_started_at", sa.DateTime(timezone=True)),
        sa.Column("activated_at", sa.DateTime(timezone=True)),
        sa.Column("failed_at", sa.DateTime(timezone=True)),
        sa.Column("deactivated_at", sa.DateTime(timezone=True)),
        _id(),
        *_times(),
        sa.CheckConstraint(
            "status IN ('queued', 'deploying', 'active', 'paused', 'failed', 'revoked')",
            name=("ck_monitoring_agent_deployments_monitoring_agent_deployment_status"),
        ),
        sa.CheckConstraint(
            "length(config_sha256) = 64",
            name=(
                "ck_monitoring_agent_deployments_monitoring_agent_deployment_config_sha256_length"
            ),
        ),
        sa.CheckConstraint(
            "failure_code IS NULL OR failure_code IN "
            "('validation_failed', 'edge_offline', 'provider_unavailable', 'deployment_failed')",
            name=("ck_monitoring_agent_deployments_monitoring_agent_deployment_failure_code"),
        ),
        sa.CheckConstraint(
            "(status = 'failed' AND failure_code IS NOT NULL AND failed_at IS NOT NULL) "
            "OR (status != 'failed' AND failure_code IS NULL AND failed_at IS NULL)",
            name=("ck_monitoring_agent_deployments_monitoring_agent_deployment_failure_state"),
        ),
        sa.CheckConstraint(
            "status != 'active' OR activated_at IS NOT NULL",
            name=("ck_monitoring_agent_deployments_monitoring_agent_deployment_active_timestamp"),
        ),
        _org_fk(),
        sa.ForeignKeyConstraint(["site_id"], ["sites.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["edge_device_id"], ["edge_devices.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["camera_id"], ["cameras.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["agent_version_id"], ["monitoring_agent_versions.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(["deployed_by_user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_monitoring_agent_deployments_organization_status",
        "monitoring_agent_deployments",
        ["organization_id", "status"],
    )
    op.create_index(
        "ix_monitoring_agent_deployments_edge_camera",
        "monitoring_agent_deployments",
        ["edge_device_id", "camera_id"],
    )
    op.create_index(
        "ix_monitoring_agent_deployments_agent_version",
        "monitoring_agent_deployments",
        ["agent_version_id", "created_at"],
    )


def downgrade() -> None:
    for index_name in (
        "ix_monitoring_agent_deployments_agent_version",
        "ix_monitoring_agent_deployments_edge_camera",
        "ix_monitoring_agent_deployments_organization_status",
    ):
        op.drop_index(index_name, table_name="monitoring_agent_deployments")
    op.drop_table("monitoring_agent_deployments")

    for index_name in (
        "ix_clip_export_jobs_edge_status",
        "ix_clip_export_jobs_camera_created",
        "ix_clip_export_jobs_organization_status_created",
    ):
        op.drop_index(index_name, table_name="clip_export_jobs")
    op.drop_table("clip_export_jobs")

    with op.batch_alter_table("incident_evidence") as batch_op:
        batch_op.drop_constraint(
            op.f("ck_incident_evidence_incident_evidence_reference_matches_type"),
            type_="check",
        )
        batch_op.create_check_constraint(
            "ck_incident_evidence_incident_evidence_reference",
            "event_id IS NOT NULL OR clip_id IS NOT NULL OR search_result_id IS NOT NULL",
        )
        batch_op.drop_constraint(
            op.f("fk_incident_evidence_event_media_id_event_media"),
            type_="foreignkey",
        )
        batch_op.drop_column("event_media_id")

    with op.batch_alter_table("search_results") as batch_op:
        batch_op.drop_constraint(
            op.f("ck_search_results_search_result_reference_matches_kind"),
            type_="check",
        )
        batch_op.create_check_constraint(
            "ck_search_results_search_result_evidence_kind",
            "evidence_kind IN ('event', 'clip', 'recording_segment')",
        )

    with op.batch_alter_table("monitoring_agent_assignments") as batch_op:
        batch_op.drop_constraint(
            op.f(
                "ck_monitoring_agent_assignments_monitoring_agent_assignment_zone_requires_camera"
            ),
            type_="check",
        )

    with op.batch_alter_table("clip_share_links") as batch_op:
        batch_op.drop_constraint(
            op.f("ck_clip_share_links_clip_share_link_future_expiry"),
            type_="check",
        )

    op.drop_column("search_jobs", "failed_at")

    for table_name in ("areas", "floors", "buildings"):
        with op.batch_alter_table(table_name) as batch_op:
            batch_op.drop_constraint(
                op.f(f"fk_{table_name}_created_by_user_id_users"),
                type_="foreignkey",
            )
            batch_op.drop_column("created_by_user_id")
