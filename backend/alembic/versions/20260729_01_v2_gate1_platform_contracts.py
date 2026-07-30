"""Vision OS v2 Gate 1 platform contracts.

Revision ID: 20260729_01
Revises: 20260727_01
Create Date: 2026-07-29 12:00:00
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "20260729_01"
down_revision = "20260727_01"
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
    op.create_table(
        "buildings",
        _org(),
        sa.Column("site_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("code", sa.String(80)),
        sa.Column("enabled", sa.Boolean(), server_default=sa.true(), nullable=False),
        _id(),
        *_times(),
        sa.Column("deleted_at", sa.DateTime(timezone=True)),
        _org_fk(),
        sa.ForeignKeyConstraint(["site_id"], ["sites.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("organization_id", "site_id", "name", name="uq_buildings_site_name"),
    )
    op.create_index("ix_buildings_organization_site", "buildings", ["organization_id", "site_id"])

    op.create_table(
        "floors",
        _org(),
        sa.Column("site_id", sa.Uuid(), nullable=False),
        sa.Column("building_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("level_label", sa.String(80)),
        sa.Column("sort_order", sa.Integer(), server_default="0", nullable=False),
        sa.Column("enabled", sa.Boolean(), server_default=sa.true(), nullable=False),
        _id(),
        *_times(),
        sa.Column("deleted_at", sa.DateTime(timezone=True)),
        _org_fk(),
        sa.ForeignKeyConstraint(["site_id"], ["sites.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["building_id"], ["buildings.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "organization_id", "building_id", "name", name="uq_floors_building_name"
        ),
    )
    op.create_index("ix_floors_organization_site", "floors", ["organization_id", "site_id"])
    op.create_index("ix_floors_building_sort", "floors", ["building_id", "sort_order"])

    op.create_table(
        "areas",
        _org(),
        sa.Column("site_id", sa.Uuid(), nullable=False),
        sa.Column("building_id", sa.Uuid()),
        sa.Column("floor_id", sa.Uuid()),
        sa.Column("parent_area_id", sa.Uuid()),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("area_type", sa.String(80), server_default="general", nullable=False),
        sa.Column("enabled", sa.Boolean(), server_default=sa.true(), nullable=False),
        _id(),
        *_times(),
        sa.Column("deleted_at", sa.DateTime(timezone=True)),
        sa.CheckConstraint(
            "floor_id IS NULL OR building_id IS NOT NULL",
            name="ck_areas_area_floor_requires_building",
        ),
        _org_fk(),
        sa.ForeignKeyConstraint(["site_id"], ["sites.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["building_id"], ["buildings.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["floor_id"], ["floors.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["parent_area_id"], ["areas.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("organization_id", "site_id", "name", name="uq_areas_site_name"),
    )
    op.create_index("ix_areas_organization_site", "areas", ["organization_id", "site_id"])
    op.create_index("ix_areas_floor", "areas", ["floor_id"])
    op.create_index("ix_areas_parent", "areas", ["parent_area_id"])

    op.create_table(
        "recording_policies",
        _org(),
        sa.Column("site_id", sa.Uuid()),
        sa.Column("camera_id", sa.Uuid()),
        sa.Column("created_by_user_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("recording_mode", sa.String(32), server_default="continuous", nullable=False),
        sa.Column("retention_days", sa.Integer(), nullable=False),
        sa.Column("segment_duration_seconds", sa.Integer(), server_default="10", nullable=False),
        sa.Column("record_audio", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("enabled", sa.Boolean(), server_default=sa.true(), nullable=False),
        _id(),
        *_times(),
        sa.CheckConstraint(
            "(site_id IS NULL AND camera_id IS NULL) OR "
            "(site_id IS NOT NULL AND camera_id IS NULL) OR "
            "(site_id IS NULL AND camera_id IS NOT NULL)",
            name="ck_recording_policies_recording_policy_single_scope",
        ),
        sa.CheckConstraint(
            "retention_days > 0", name="ck_recording_policies_recording_policy_retention_positive"
        ),
        sa.CheckConstraint(
            "segment_duration_seconds BETWEEN 2 AND 600",
            name="ck_recording_policies_recording_policy_segment_duration",
        ),
        sa.CheckConstraint(
            "recording_mode IN ('continuous', 'motion', 'event')",
            name="ck_recording_policies_recording_policy_mode",
        ),
        _org_fk(),
        sa.ForeignKeyConstraint(["site_id"], ["sites.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["camera_id"], ["cameras.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_recording_policies_organization_enabled",
        "recording_policies",
        ["organization_id", "enabled"],
    )
    op.create_index("ix_recording_policies_site", "recording_policies", ["site_id"])
    op.create_index("ix_recording_policies_camera", "recording_policies", ["camera_id"])

    op.create_table(
        "recording_segments",
        _org(),
        sa.Column("edge_device_id", sa.Uuid(), nullable=False),
        sa.Column("camera_id", sa.Uuid(), nullable=False),
        sa.Column("edge_segment_id", sa.String(255), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("byte_size", sa.BigInteger(), nullable=False),
        sa.Column("checksum_sha256", sa.String(64)),
        sa.Column("storage_tier", sa.String(32), server_default="edge_local", nullable=False),
        sa.Column("status", sa.String(32), server_default="available", nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        _id(),
        *_times(),
        sa.CheckConstraint(
            "ended_at > started_at", name="ck_recording_segments_recording_segment_time_range"
        ),
        sa.CheckConstraint(
            "byte_size >= 0", name="ck_recording_segments_recording_segment_byte_size"
        ),
        sa.CheckConstraint(
            "status IN ('available', 'uploading', 'missing', 'expired', 'deleted')",
            name="ck_recording_segments_recording_segment_status",
        ),
        _org_fk(),
        sa.ForeignKeyConstraint(["edge_device_id"], ["edge_devices.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["camera_id"], ["cameras.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "organization_id",
            "camera_id",
            "edge_segment_id",
            name="uq_recording_segments_edge_segment",
        ),
    )
    op.create_index(
        "ix_recording_segments_camera_started",
        "recording_segments",
        ["organization_id", "camera_id", "started_at"],
    )
    op.create_index("ix_recording_segments_expiry", "recording_segments", ["expires_at"])

    op.create_table(
        "clips",
        _org(),
        sa.Column("camera_id", sa.Uuid(), nullable=False),
        sa.Column("event_id", sa.Uuid()),
        sa.Column("requested_by_user_id", sa.Uuid(), nullable=False),
        sa.Column("title", sa.String(255)),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(32), server_default="pending", nullable=False),
        sa.Column("storage_key", sa.String(512)),
        sa.Column("content_type", sa.String(120)),
        sa.Column("size_bytes", sa.BigInteger()),
        sa.Column("checksum_sha256", sa.String(64)),
        sa.Column("retention_expires_at", sa.DateTime(timezone=True)),
        sa.Column("revoked_at", sa.DateTime(timezone=True)),
        _id(),
        *_times(),
        sa.CheckConstraint("ended_at > started_at", name="ck_clips_clip_time_range"),
        sa.CheckConstraint("size_bytes IS NULL OR size_bytes >= 0", name="ck_clips_clip_size"),
        sa.CheckConstraint(
            "status IN ('pending', 'ready', 'failed', 'expired', 'revoked')",
            name="ck_clips_clip_status",
        ),
        _org_fk(),
        sa.ForeignKeyConstraint(["camera_id"], ["cameras.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["event_id"], ["events.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["requested_by_user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_clips_organization_created", "clips", ["organization_id", "created_at"])
    op.create_index("ix_clips_camera_started", "clips", ["camera_id", "started_at"])
    op.create_index("ix_clips_event", "clips", ["event_id"])

    op.create_table(
        "clip_share_links",
        _org(),
        sa.Column("clip_id", sa.Uuid(), nullable=False),
        sa.Column("created_by_user_id", sa.Uuid(), nullable=False),
        sa.Column("token_digest", sa.String(64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("max_views", sa.Integer()),
        sa.Column("view_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("watermark_enabled", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True)),
        _id(),
        *_times(),
        sa.CheckConstraint(
            "max_views IS NULL OR max_views > 0",
            name="ck_clip_share_links_clip_share_link_max_views",
        ),
        sa.CheckConstraint(
            "view_count >= 0", name="ck_clip_share_links_clip_share_link_view_count"
        ),
        _org_fk(),
        sa.ForeignKeyConstraint(["clip_id"], ["clips.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("token_digest", name="uq_clip_share_links_token_digest"),
    )
    op.create_index(
        "ix_clip_share_links_organization_expiry",
        "clip_share_links",
        ["organization_id", "expires_at"],
    )
    op.create_index("ix_clip_share_links_clip", "clip_share_links", ["clip_id"])
    op.create_table(
        "search_jobs",
        _org(),
        sa.Column("requested_by_user_id", sa.Uuid(), nullable=False),
        sa.Column("query_text", sa.String(1000)),
        sa.Column("structured_filters", sa.JSON(), nullable=False),
        sa.Column("interpreted_filters", sa.JSON()),
        sa.Column("status", sa.String(32), server_default="queued", nullable=False),
        sa.Column("result_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True)),
        sa.Column("completed_at", sa.DateTime(timezone=True)),
        sa.Column("expires_at", sa.DateTime(timezone=True)),
        sa.Column("error_code", sa.String(100)),
        _id(),
        *_times(),
        sa.CheckConstraint(
            "status IN ('queued', 'running', 'completed', 'failed', 'cancelled')",
            name="ck_search_jobs_search_job_status",
        ),
        sa.CheckConstraint("result_count >= 0", name="ck_search_jobs_search_job_result_count"),
        _org_fk(),
        sa.ForeignKeyConstraint(["requested_by_user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_search_jobs_organization_created", "search_jobs", ["organization_id", "created_at"]
    )
    op.create_index(
        "ix_search_jobs_requester_created", "search_jobs", ["requested_by_user_id", "created_at"]
    )

    op.create_table(
        "monitoring_agents",
        _org(),
        sa.Column("created_by_user_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("intent", sa.Text(), nullable=False),
        sa.Column("status", sa.String(32), server_default="draft", nullable=False),
        _id(),
        *_times(),
        sa.Column("deleted_at", sa.DateTime(timezone=True)),
        sa.CheckConstraint(
            "status IN ('draft', 'evaluated', 'active', 'paused', 'deprecated')",
            name="ck_monitoring_agents_monitoring_agent_status",
        ),
        _org_fk(),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_monitoring_agents_organization_status",
        "monitoring_agents",
        ["organization_id", "status"],
    )
    op.create_index(
        "ix_monitoring_agents_organization_name", "monitoring_agents", ["organization_id", "name"]
    )

    op.create_table(
        "monitoring_agent_versions",
        _org(),
        sa.Column("agent_id", sa.Uuid(), nullable=False),
        sa.Column("created_by_user_id", sa.Uuid(), nullable=False),
        sa.Column("version_number", sa.Integer(), nullable=False),
        sa.Column("capability", sa.String(120), nullable=False),
        sa.Column("rule_config", sa.JSON(), nullable=False),
        sa.Column("provider_requirements", sa.JSON(), nullable=False),
        sa.Column("evidence_pre_seconds", sa.Integer(), server_default="5", nullable=False),
        sa.Column("evidence_post_seconds", sa.Integer(), server_default="10", nullable=False),
        sa.Column(
            "evaluation_status", sa.String(32), server_default="not_evaluated", nullable=False
        ),
        sa.Column("last_validated_at", sa.DateTime(timezone=True)),
        sa.Column("published_at", sa.DateTime(timezone=True)),
        _id(),
        *_times(),
        sa.CheckConstraint(
            "version_number > 0",
            name="ck_monitoring_agent_versions_monitoring_agent_version_positive",
        ),
        sa.CheckConstraint(
            "evaluation_status IN ('not_evaluated', 'passed', 'failed', 'expired')",
            name="ck_monitoring_agent_versions_monitoring_agent_evaluation_status",
        ),
        _org_fk(),
        sa.ForeignKeyConstraint(["agent_id"], ["monitoring_agents.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "uq_monitoring_agent_versions_number",
        "monitoring_agent_versions",
        ["agent_id", "version_number"],
        unique=True,
    )
    op.create_index(
        "ix_monitoring_agent_versions_organization_capability",
        "monitoring_agent_versions",
        ["organization_id", "capability"],
    )

    op.create_table(
        "monitoring_agent_assignments",
        _org(),
        sa.Column("agent_version_id", sa.Uuid(), nullable=False),
        sa.Column("site_id", sa.Uuid()),
        sa.Column("camera_id", sa.Uuid()),
        sa.Column("zone_id", sa.Uuid()),
        sa.Column("assigned_by_user_id", sa.Uuid(), nullable=False),
        sa.Column("schedule_config", sa.JSON()),
        sa.Column("enabled", sa.Boolean(), server_default=sa.true(), nullable=False),
        _id(),
        *_times(),
        sa.CheckConstraint(
            "(camera_id IS NOT NULL AND site_id IS NULL) OR "
            "(camera_id IS NULL AND site_id IS NOT NULL)",
            name="ck_monitoring_agent_assignments_monitoring_agent_assignment_single_scope",
        ),
        _org_fk(),
        sa.ForeignKeyConstraint(
            ["agent_version_id"], ["monitoring_agent_versions.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(["site_id"], ["sites.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["camera_id"], ["cameras.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["zone_id"], ["zones.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["assigned_by_user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_monitoring_agent_assignments_organization_enabled",
        "monitoring_agent_assignments",
        ["organization_id", "enabled"],
    )
    op.create_index(
        "ix_monitoring_agent_assignments_camera", "monitoring_agent_assignments", ["camera_id"]
    )
    op.create_index(
        "ix_monitoring_agent_assignments_site", "monitoring_agent_assignments", ["site_id"]
    )

    op.create_table(
        "incidents",
        _org(),
        sa.Column("site_id", sa.Uuid()),
        sa.Column("created_by_user_id", sa.Uuid(), nullable=False),
        sa.Column("owner_user_id", sa.Uuid()),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("description", sa.Text()),
        sa.Column("severity", sa.String(32), server_default="medium", nullable=False),
        sa.Column("status", sa.String(32), server_default="open", nullable=False),
        sa.Column("acknowledged_at", sa.DateTime(timezone=True)),
        sa.Column("resolved_at", sa.DateTime(timezone=True)),
        sa.Column("closed_at", sa.DateTime(timezone=True)),
        _id(),
        *_times(),
        sa.Column("deleted_at", sa.DateTime(timezone=True)),
        sa.CheckConstraint(
            "status IN ('open', 'acknowledged', 'investigating', 'resolved', 'closed')",
            name="ck_incidents_incident_status",
        ),
        sa.CheckConstraint(
            "severity IN ('low', 'medium', 'high', 'critical')",
            name="ck_incidents_incident_severity",
        ),
        _org_fk(),
        sa.ForeignKeyConstraint(["site_id"], ["sites.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["owner_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_incidents_organization_status_created",
        "incidents",
        ["organization_id", "status", "created_at"],
    )
    op.create_index("ix_incidents_site_created", "incidents", ["site_id", "created_at"])
    op.create_index("ix_incidents_owner_status", "incidents", ["owner_user_id", "status"])

    op.create_table(
        "search_results",
        _org(),
        sa.Column("search_job_id", sa.Uuid(), nullable=False),
        sa.Column("camera_id", sa.Uuid(), nullable=False),
        sa.Column("event_id", sa.Uuid()),
        sa.Column("clip_id", sa.Uuid()),
        sa.Column("recording_segment_id", sa.Uuid()),
        sa.Column("evidence_kind", sa.String(32), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("rank", sa.Integer(), nullable=False),
        sa.Column("model_score", sa.Float()),
        sa.Column("match_summary", sa.JSON(), nullable=False),
        _id(),
        *_times(),
        sa.CheckConstraint(
            "model_score IS NULL OR (model_score >= 0 AND model_score <= 1)",
            name="ck_search_results_search_result_model_score",
        ),
        sa.CheckConstraint(
            "evidence_kind IN ('event', 'clip', 'recording_segment')",
            name="ck_search_results_search_result_evidence_kind",
        ),
        _org_fk(),
        sa.ForeignKeyConstraint(["search_job_id"], ["search_jobs.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["camera_id"], ["cameras.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["event_id"], ["events.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["clip_id"], ["clips.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(
            ["recording_segment_id"], ["recording_segments.id"], ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_search_results_job_rank", "search_results", ["search_job_id", "rank"])
    op.create_index(
        "ix_search_results_organization_occurred",
        "search_results",
        ["organization_id", "occurred_at"],
    )

    op.create_table(
        "incident_evidence",
        _org(),
        sa.Column("incident_id", sa.Uuid(), nullable=False),
        sa.Column("added_by_user_id", sa.Uuid(), nullable=False),
        sa.Column("evidence_type", sa.String(32), nullable=False),
        sa.Column("event_id", sa.Uuid()),
        sa.Column("clip_id", sa.Uuid()),
        sa.Column("search_result_id", sa.Uuid()),
        sa.Column("title", sa.String(255)),
        sa.Column("note", sa.Text()),
        _id(),
        *_times(),
        sa.CheckConstraint(
            "evidence_type IN ('event', 'clip', 'search_result', 'snapshot', 'file')",
            name="ck_incident_evidence_incident_evidence_type",
        ),
        sa.CheckConstraint(
            "event_id IS NOT NULL OR clip_id IS NOT NULL OR search_result_id IS NOT NULL",
            name="ck_incident_evidence_incident_evidence_reference",
        ),
        _org_fk(),
        sa.ForeignKeyConstraint(["incident_id"], ["incidents.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["added_by_user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["event_id"], ["events.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["clip_id"], ["clips.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["search_result_id"], ["search_results.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_incident_evidence_incident_created", "incident_evidence", ["incident_id", "created_at"]
    )
    op.create_index("ix_incident_evidence_organization", "incident_evidence", ["organization_id"])
    op.create_table(
        "runtime_telemetry_samples",
        _org(),
        sa.Column("edge_device_id", sa.Uuid(), nullable=False),
        sa.Column("camera_id", sa.Uuid()),
        sa.Column("sampled_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("provider", sa.String(80), nullable=False),
        sa.Column("active_device", sa.String(120)),
        sa.Column("model_name", sa.String(120)),
        sa.Column("model_version", sa.String(120)),
        sa.Column("tracker_name", sa.String(120)),
        sa.Column("fallback_used", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("inference_fps", sa.Float()),
        sa.Column("inference_latency_p95_ms", sa.Float()),
        sa.Column("frame_age_p95_ms", sa.Float()),
        sa.Column("dropped_frames", sa.Integer()),
        sa.Column("queue_depth", sa.Integer()),
        sa.Column("cpu_percent", sa.Float()),
        sa.Column("memory_mb", sa.Float()),
        sa.Column("gpu_percent", sa.Float()),
        sa.Column("gpu_memory_mb", sa.Float()),
        sa.Column("error_code", sa.String(100)),
        _id(),
        *_times(),
        sa.CheckConstraint(
            "inference_fps IS NULL OR inference_fps >= 0",
            name="ck_runtime_telemetry_samples_runtime_telemetry_inference_fps",
        ),
        sa.CheckConstraint(
            "inference_latency_p95_ms IS NULL OR inference_latency_p95_ms >= 0",
            name="ck_runtime_telemetry_samples_runtime_telemetry_latency",
        ),
        sa.CheckConstraint(
            "dropped_frames IS NULL OR dropped_frames >= 0",
            name="ck_runtime_telemetry_samples_runtime_telemetry_dropped_frames",
        ),
        _org_fk(),
        sa.ForeignKeyConstraint(["edge_device_id"], ["edge_devices.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["camera_id"], ["cameras.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_runtime_telemetry_edge_sampled",
        "runtime_telemetry_samples",
        ["organization_id", "edge_device_id", "sampled_at"],
    )
    op.create_index(
        "ix_runtime_telemetry_camera_sampled",
        "runtime_telemetry_samples",
        ["camera_id", "sampled_at"],
    )


def downgrade() -> None:
    drops = (
        (
            "runtime_telemetry_samples",
            ("ix_runtime_telemetry_camera_sampled", "ix_runtime_telemetry_edge_sampled"),
        ),
        (
            "incident_evidence",
            ("ix_incident_evidence_organization", "ix_incident_evidence_incident_created"),
        ),
        (
            "search_results",
            ("ix_search_results_organization_occurred", "ix_search_results_job_rank"),
        ),
        (
            "incidents",
            (
                "ix_incidents_owner_status",
                "ix_incidents_site_created",
                "ix_incidents_organization_status_created",
            ),
        ),
        (
            "monitoring_agent_assignments",
            (
                "ix_monitoring_agent_assignments_site",
                "ix_monitoring_agent_assignments_camera",
                "ix_monitoring_agent_assignments_organization_enabled",
            ),
        ),
        (
            "monitoring_agent_versions",
            (
                "ix_monitoring_agent_versions_organization_capability",
                "uq_monitoring_agent_versions_number",
            ),
        ),
        (
            "monitoring_agents",
            ("ix_monitoring_agents_organization_name", "ix_monitoring_agents_organization_status"),
        ),
        (
            "search_jobs",
            ("ix_search_jobs_requester_created", "ix_search_jobs_organization_created"),
        ),
        (
            "clip_share_links",
            ("ix_clip_share_links_clip", "ix_clip_share_links_organization_expiry"),
        ),
        ("clips", ("ix_clips_event", "ix_clips_camera_started", "ix_clips_organization_created")),
        (
            "recording_segments",
            ("ix_recording_segments_expiry", "ix_recording_segments_camera_started"),
        ),
        (
            "recording_policies",
            (
                "ix_recording_policies_camera",
                "ix_recording_policies_site",
                "ix_recording_policies_organization_enabled",
            ),
        ),
        ("areas", ("ix_areas_parent", "ix_areas_floor", "ix_areas_organization_site")),
        ("floors", ("ix_floors_building_sort", "ix_floors_organization_site")),
        ("buildings", ("ix_buildings_organization_site",)),
    )
    for table_name, indexes in drops:
        for index_name in indexes:
            op.drop_index(index_name, table_name=table_name)
        op.drop_table(table_name)
