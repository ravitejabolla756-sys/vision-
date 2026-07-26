"""model registry feedback and controlled rollouts

Revision ID: 20260726_02
Revises: 20260726_01
Create Date: 2026-07-26 15:00:00
"""

from __future__ import annotations

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "20260726_02"
down_revision = "20260726_01"
branch_labels = None
depends_on = None

RELEASE_STATUS_VALUES = (
    "draft",
    "evaluated",
    "shadow",
    "canary",
    "approved",
    "deprecated",
    "revoked",
)
ASSIGNMENT_SCOPE_VALUES = ("organization", "site", "edge_device", "camera")
ROLLOUT_MODE_VALUES = ("active", "shadow", "canary")
PERFORMANCE_SOURCE_VALUES = ("evaluation", "shadow", "canary", "production")
FEEDBACK_CATEGORY_VALUES = (
    "correct",
    "false_positive",
    "wrong_count",
    "missed_context",
    "wrong_event_type",
    "uncertain",
    "poor_media",
    "model_failure",
)
_ENUMS = (
    ("model_release_status", RELEASE_STATUS_VALUES),
    ("model_assignment_scope", ASSIGNMENT_SCOPE_VALUES),
    ("model_rollout_mode", ROLLOUT_MODE_VALUES),
    ("model_performance_source", PERFORMANCE_SOURCE_VALUES),
    ("event_feedback_category", FEEDBACK_CATEGORY_VALUES),
)


def _enum(name: str, values: tuple[str, ...]) -> sa.types.TypeEngine[object]:
    return sa.Enum(*values, name=name, create_constraint=True).with_variant(
        postgresql.ENUM(*values, name=name, create_type=False), "postgresql"
    )


release_status = _enum("model_release_status", RELEASE_STATUS_VALUES)
assignment_scope = _enum("model_assignment_scope", ASSIGNMENT_SCOPE_VALUES)
rollout_mode = _enum("model_rollout_mode", ROLLOUT_MODE_VALUES)
performance_source = _enum("model_performance_source", PERFORMANCE_SOURCE_VALUES)
feedback_category = _enum("event_feedback_category", FEEDBACK_CATEGORY_VALUES)


def _timestamps() -> list[sa.Column[object]]:
    return [
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    ]


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        for enum_name, values in _ENUMS:
            postgresql.ENUM(*values, name=enum_name).create(bind, checkfirst=True)
    op.create_table(
        "sites",
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("created_by_user_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        *_timestamps(),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("organization_id", "name", name="uq_sites_organization_name"),
    )
    op.create_index("ix_sites_organization_created_at", "sites", ["organization_id", "created_at"])
    with op.batch_alter_table("cameras") as batch:
        batch.add_column(sa.Column("site_id", sa.Uuid(), nullable=True))
        batch.create_foreign_key(
            "fk_cameras_site_id_sites", "sites", ["site_id"], ["id"], ondelete="SET NULL"
        )

    op.create_table(
        "model_registry_entries",
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("model_name", sa.String(length=120), nullable=False),
        sa.Column("model_type", sa.String(length=80), nullable=False),
        sa.Column("version", sa.String(length=120), nullable=False),
        sa.Column("sha256", sa.String(length=64), nullable=False),
        sa.Column("runtime", sa.String(length=80), nullable=False),
        sa.Column("input_shape", sa.JSON(), nullable=False),
        sa.Column("output_contract", sa.JSON(), nullable=False),
        sa.Column("supported_classes", sa.JSON(), nullable=False),
        sa.Column("license_name", sa.String(length=255), nullable=False),
        sa.Column("dataset_version", sa.String(length=120), nullable=False),
        sa.Column("evaluation_report_version", sa.String(length=120), nullable=True),
        sa.Column("target_hardware", sa.JSON(), nullable=False),
        sa.Column("release_status", release_status, nullable=False),
        sa.Column("created_by_user_id", sa.Uuid(), nullable=False),
        sa.Column("approved_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        *_timestamps(),
        sa.CheckConstraint(
            "length(sha256) = 64", name="ck_model_registry_entries_model_sha256_length"
        ),
        sa.ForeignKeyConstraint(["approved_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "organization_id", "model_name", "version", name="uq_model_registry_org_name_version"
        ),
        sa.UniqueConstraint("organization_id", "sha256", name="uq_model_registry_org_sha256"),
    )
    op.create_index(
        "ix_model_registry_org_type_status",
        "model_registry_entries",
        ["organization_id", "model_type", "release_status"],
    )
    op.create_table(
        "model_release_transitions",
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("model_id", sa.Uuid(), nullable=False),
        sa.Column("from_status", release_status, nullable=False),
        sa.Column("to_status", release_status, nullable=False),
        sa.Column("changed_by_user_id", sa.Uuid(), nullable=False),
        sa.Column("evaluation_evidence", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(["changed_by_user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["model_id"], ["model_registry_entries.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_model_release_transitions_org_model_created",
        "model_release_transitions",
        ["organization_id", "model_id", "created_at"],
    )
    op.create_table(
        "model_deployment_assignments",
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("model_id", sa.Uuid(), nullable=False),
        sa.Column("detection_pack", sa.String(length=80), nullable=False),
        sa.Column("scope", assignment_scope, nullable=False),
        sa.Column("rollout_mode", rollout_mode, nullable=False),
        sa.Column("site_id", sa.Uuid(), nullable=True),
        sa.Column("edge_device_id", sa.Uuid(), nullable=True),
        sa.Column("camera_id", sa.Uuid(), nullable=True),
        sa.Column("assigned_by_user_id", sa.Uuid(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("supersedes_assignment_id", sa.Uuid(), nullable=True),
        sa.Column("rollback_of_assignment_id", sa.Uuid(), nullable=True),
        sa.Column("deactivated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("rolled_back_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("rolled_back_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        *_timestamps(),
        sa.CheckConstraint(
            "(scope = 'organization' AND site_id IS NULL "
            "AND edge_device_id IS NULL AND camera_id IS NULL) OR "
            "(scope = 'site' AND site_id IS NOT NULL "
            "AND edge_device_id IS NULL AND camera_id IS NULL) OR "
            "(scope = 'edge_device' AND site_id IS NULL "
            "AND edge_device_id IS NOT NULL AND camera_id IS NULL) OR "
            "(scope = 'camera' AND site_id IS NULL "
            "AND edge_device_id IS NULL AND camera_id IS NOT NULL)",
            name="ck_model_deployment_assignments_scope_target",
        ),
        sa.ForeignKeyConstraint(["assigned_by_user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["camera_id"], ["cameras.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["edge_device_id"], ["edge_devices.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["model_id"], ["model_registry_entries.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["rollback_of_assignment_id"], ["model_deployment_assignments.id"], ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(["rolled_back_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["site_id"], ["sites.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["supersedes_assignment_id"], ["model_deployment_assignments.id"], ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_model_assignments_org_active_pack",
        "model_deployment_assignments",
        ["organization_id", "is_active", "detection_pack"],
    )
    op.create_index(
        "ix_model_assignments_edge_active",
        "model_deployment_assignments",
        ["edge_device_id", "is_active"],
    )
    op.create_index(
        "ix_model_assignments_camera_active",
        "model_deployment_assignments",
        ["camera_id", "is_active"],
    )
    op.create_table(
        "model_performance_reports",
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("source_report_id", sa.String(length=160), nullable=False),
        sa.Column("model_id", sa.Uuid(), nullable=False),
        sa.Column("comparison_model_id", sa.Uuid(), nullable=True),
        sa.Column("assignment_id", sa.Uuid(), nullable=True),
        sa.Column("camera_id", sa.Uuid(), nullable=True),
        sa.Column("edge_device_id", sa.Uuid(), nullable=True),
        sa.Column("source", performance_source, nullable=False),
        sa.Column("window_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("window_end", sa.DateTime(timezone=True), nullable=False),
        sa.Column("labelled_sample_count", sa.Integer(), nullable=True),
        sa.Column("camera_count", sa.Integer(), nullable=False),
        sa.Column("camera_hours", sa.Float(), nullable=True),
        sa.Column("precision", sa.Float(), nullable=True),
        sa.Column("recall", sa.Float(), nullable=True),
        sa.Column("count_mae", sa.Float(), nullable=True),
        sa.Column("false_alerts_per_camera_hour", sa.Float(), nullable=True),
        sa.Column("event_delay_ms", sa.Float(), nullable=True),
        sa.Column("inference_latency_ms", sa.Float(), nullable=True),
        sa.Column("hardware", sa.JSON(), nullable=False),
        sa.Column("feedback_distribution", sa.JSON(), nullable=True),
        sa.Column("regression_metrics", sa.JSON(), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        *_timestamps(),
        sa.CheckConstraint(
            "precision IS NULL OR (precision >= 0 AND precision <= 1)",
            name="ck_model_performance_reports_precision_range",
        ),
        sa.CheckConstraint(
            "recall IS NULL OR (recall >= 0 AND recall <= 1)",
            name="ck_model_performance_reports_recall_range",
        ),
        sa.ForeignKeyConstraint(
            ["assignment_id"], ["model_deployment_assignments.id"], ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(["camera_id"], ["cameras.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(
            ["comparison_model_id"], ["model_registry_entries.id"], ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(["edge_device_id"], ["edge_devices.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["model_id"], ["model_registry_entries.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "organization_id", "source_report_id", name="uq_model_performance_org_source_report"
        ),
    )
    op.create_index(
        "ix_model_performance_org_model_window",
        "model_performance_reports",
        ["organization_id", "model_id", "window_end"],
    )
    op.create_table(
        "event_feedback",
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("event_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("model_id", sa.Uuid(), nullable=True),
        sa.Column("assignment_id", sa.Uuid(), nullable=True),
        sa.Column("category", feedback_category, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(
            ["assignment_id"], ["model_deployment_assignments.id"], ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(["event_id"], ["events.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["model_id"], ["model_registry_entries.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "organization_id", "event_id", "user_id", name="uq_event_feedback_org_event_user"
        ),
    )
    op.create_index(
        "ix_event_feedback_org_model_created",
        "event_feedback",
        ["organization_id", "model_id", "created_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_event_feedback_org_model_created", table_name="event_feedback")
    op.drop_table("event_feedback")
    op.drop_index("ix_model_performance_org_model_window", table_name="model_performance_reports")
    op.drop_table("model_performance_reports")
    op.drop_index("ix_model_assignments_camera_active", table_name="model_deployment_assignments")
    op.drop_index("ix_model_assignments_edge_active", table_name="model_deployment_assignments")
    op.drop_index("ix_model_assignments_org_active_pack", table_name="model_deployment_assignments")
    op.drop_table("model_deployment_assignments")
    op.drop_index(
        "ix_model_release_transitions_org_model_created", table_name="model_release_transitions"
    )
    op.drop_table("model_release_transitions")
    op.drop_index("ix_model_registry_org_type_status", table_name="model_registry_entries")
    op.drop_table("model_registry_entries")
    with op.batch_alter_table("cameras") as batch:
        batch.drop_constraint("fk_cameras_site_id_sites", type_="foreignkey")
        batch.drop_column("site_id")
    op.drop_index("ix_sites_organization_created_at", table_name="sites")
    op.drop_table("sites")

    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        for enum_name, values in reversed(_ENUMS):
            postgresql.ENUM(*values, name=enum_name).drop(bind, checkfirst=True)
