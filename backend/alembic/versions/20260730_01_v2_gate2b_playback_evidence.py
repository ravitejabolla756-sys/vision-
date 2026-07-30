"""Add Vision OS v2 Gate 2B playback and evidence metadata.

Revision ID: 20260730_01
Revises: 20260729_03
Create Date: 2026-07-30 10:00:00
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "20260730_01"
down_revision = "20260729_03"
branch_labels = None
depends_on = None


def _id() -> sa.Column[object]:
    return sa.Column("id", sa.Uuid(), nullable=False)


def _org() -> sa.Column[object]:
    return sa.Column("organization_id", sa.Uuid(), nullable=False)


def _timestamps() -> tuple[sa.Column[object], sa.Column[object]]:
    return (
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    )


def _tenant_fks() -> tuple[sa.ForeignKeyConstraint, ...]:
    return (
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["site_id"], ["sites.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["edge_device_id"], ["edge_devices.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["camera_id"], ["cameras.id"], ondelete="CASCADE"),
    )


def upgrade() -> None:
    op.create_table(
        "recording_gaps",
        _org(),
        sa.Column("site_id", sa.Uuid(), nullable=False),
        sa.Column("edge_device_id", sa.Uuid(), nullable=False),
        sa.Column("camera_id", sa.Uuid(), nullable=False),
        sa.Column("edge_gap_id", sa.String(255)),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ended_at", sa.DateTime(timezone=True)),
        sa.Column("reason", sa.String(64), nullable=False),
        sa.Column("recovery_status", sa.String(32), server_default="open", nullable=False),
        sa.Column("source", sa.String(32), server_default="cloud_catalog", nullable=False),
        _id(),
        *_timestamps(),
        sa.CheckConstraint(
            "ended_at IS NULL OR ended_at > started_at",
            name="ck_recording_gaps_recording_gap_time_range",
        ),
        sa.CheckConstraint(
            "reason IN ('not_recorded', 'edge_offline', 'missing_segment', 'expired', "
            "'catalog_unavailable', 'camera_disconnected', 'recorder_crash', 'manual_stop', "
            "'corrupt_segment', 'storage_reserve', 'unknown')",
            name="ck_recording_gaps_recording_gap_reason",
        ),
        sa.CheckConstraint(
            "recovery_status IN ('open', 'recovered', 'unrecoverable')",
            name="ck_recording_gaps_recording_gap_recovery_status",
        ),
        *_tenant_fks(),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_recording_gaps_camera_started",
        "recording_gaps",
        ["organization_id", "camera_id", "started_at"],
    )
    op.create_index(
        "ix_recording_gaps_site_started",
        "recording_gaps",
        ["organization_id", "site_id", "started_at"],
    )

    op.create_table(
        "recording_playback_jobs",
        _org(),
        sa.Column("site_id", sa.Uuid(), nullable=False),
        sa.Column("edge_device_id", sa.Uuid(), nullable=False),
        sa.Column("camera_id", sa.Uuid(), nullable=False),
        sa.Column("requested_by_user_id", sa.Uuid(), nullable=False),
        sa.Column("idempotency_key", sa.String(128), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(32), server_default="REQUESTED", nullable=False),
        sa.Column("package_format", sa.String(32), server_default="mp4", nullable=False),
        sa.Column("asset_storage_key", sa.String(512)),
        sa.Column("asset_content_type", sa.String(120)),
        sa.Column("asset_size_bytes", sa.BigInteger()),
        sa.Column("asset_sha256", sa.String(64)),
        sa.Column("playback_expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("claimed_at", sa.DateTime(timezone=True)),
        sa.Column("ready_at", sa.DateTime(timezone=True)),
        sa.Column("failed_at", sa.DateTime(timezone=True)),
        sa.Column("failure_code", sa.String(100)),
        sa.Column("source_segment_ids", sa.String(2048)),
        _id(),
        *_timestamps(),
        sa.CheckConstraint(
            "ended_at > started_at",
            name="ck_recording_playback_jobs_recording_playback_job_time_range",
        ),
        sa.CheckConstraint(
            "status IN ('REQUESTED', 'CLAIMED', 'PREPARING', 'UPLOADING', 'READY', "
            "'FAILED', 'EXPIRED', 'CANCELLED')",
            name="ck_recording_playback_jobs_recording_playback_job_status",
        ),
        sa.CheckConstraint(
            "asset_size_bytes IS NULL OR asset_size_bytes >= 0",
            name="ck_recording_playback_jobs_playback_asset_size",
        ),
        sa.CheckConstraint(
            "asset_sha256 IS NULL OR length(asset_sha256) = 64",
            name="ck_recording_playback_jobs_playback_asset_checksum",
        ),
        *_tenant_fks(),
        sa.ForeignKeyConstraint(["requested_by_user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "organization_id",
            "idempotency_key",
            name="uq_recording_playback_jobs_organization_idempotency",
        ),
    )
    op.create_index(
        "ix_recording_playback_jobs_edge_status",
        "recording_playback_jobs",
        ["edge_device_id", "status", "created_at"],
    )
    op.create_index(
        "ix_recording_playback_jobs_organization_created",
        "recording_playback_jobs",
        ["organization_id", "created_at"],
    )

    op.create_table(
        "recording_thumbnails",
        _org(),
        sa.Column("site_id", sa.Uuid(), nullable=False),
        sa.Column("edge_device_id", sa.Uuid(), nullable=False),
        sa.Column("camera_id", sa.Uuid(), nullable=False),
        sa.Column("source_segment_id", sa.Uuid(), nullable=False),
        sa.Column("requested_by_user_id", sa.Uuid(), nullable=False),
        sa.Column("bucket_started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("capture_timestamp", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(32), server_default="REQUESTED", nullable=False),
        sa.Column("storage_key", sa.String(512)),
        sa.Column("content_type", sa.String(120)),
        sa.Column("width", sa.Integer(), nullable=False),
        sa.Column("height", sa.Integer(), nullable=False),
        sa.Column("byte_size", sa.BigInteger(), server_default="0", nullable=False),
        sa.Column("checksum_sha256", sa.String(64)),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("failed_at", sa.DateTime(timezone=True)),
        sa.Column("failure_code", sa.String(100)),
        _id(),
        *_timestamps(),
        sa.CheckConstraint(
            "width > 0 AND height > 0",
            name="ck_recording_thumbnails_recording_thumbnail_dimensions",
        ),
        sa.CheckConstraint(
            "byte_size >= 0", name="ck_recording_thumbnails_recording_thumbnail_byte_size"
        ),
        sa.CheckConstraint(
            "checksum_sha256 IS NULL OR length(checksum_sha256) = 64",
            name="ck_recording_thumbnails_recording_thumbnail_checksum",
        ),
        sa.CheckConstraint(
            "status IN ('REQUESTED', 'CLAIMED', 'READY', 'FAILED', 'EXPIRED')",
            name="ck_recording_thumbnails_recording_thumbnail_status",
        ),
        *_tenant_fks(),
        sa.ForeignKeyConstraint(
            ["source_segment_id"], ["recording_segments.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(["requested_by_user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "organization_id",
            "camera_id",
            "bucket_started_at",
            name="uq_recording_thumbnails_camera_bucket",
        ),
    )
    op.create_index(
        "ix_recording_thumbnails_camera_bucket",
        "recording_thumbnails",
        ["organization_id", "camera_id", "bucket_started_at"],
    )
    op.create_index(
        "ix_recording_thumbnails_edge_status", "recording_thumbnails", ["edge_device_id", "status"]
    )

    op.create_table(
        "evidence_archives",
        _org(),
        sa.Column("site_id", sa.Uuid(), nullable=False),
        sa.Column("camera_id", sa.Uuid(), nullable=False),
        sa.Column("clip_id", sa.Uuid(), nullable=False),
        sa.Column("created_by_user_id", sa.Uuid(), nullable=False),
        sa.Column("related_event_id", sa.Uuid()),
        sa.Column("related_incident_id", sa.Uuid()),
        sa.Column("requested_started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("requested_ended_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("actual_started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("actual_ended_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("source_segment_ids", sa.String(2048), nullable=False),
        sa.Column("storage_key", sa.String(512), nullable=False),
        sa.Column("checksum_sha256", sa.String(64)),
        sa.Column("byte_size", sa.BigInteger(), nullable=False),
        sa.Column("media_format", sa.String(32), nullable=False),
        sa.Column("codec", sa.String(50)),
        sa.Column("status", sa.String(32), server_default="VERIFYING", nullable=False),
        sa.Column(
            "protection_status", sa.String(32), server_default="evidence_linked", nullable=False
        ),
        sa.Column("failure_code", sa.String(100)),
        _id(),
        *_timestamps(),
        sa.CheckConstraint(
            "status IN ('VERIFYING', 'AVAILABLE', 'FAILED')",
            name="ck_evidence_archives_evidence_archive_status",
        ),
        sa.CheckConstraint(
            "checksum_sha256 IS NULL OR length(checksum_sha256) = 64",
            name="ck_evidence_archives_evidence_archive_checksum",
        ),
        sa.CheckConstraint(
            "byte_size >= 0", name="ck_evidence_archives_evidence_archive_byte_size"
        ),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["site_id"], ["sites.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["camera_id"], ["cameras.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["clip_id"], ["clips.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["related_event_id"], ["events.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["related_incident_id"], ["incidents.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("organization_id", "clip_id", name="uq_evidence_archives_clip"),
    )
    op.create_index(
        "ix_evidence_archives_organization_created",
        "evidence_archives",
        ["organization_id", "created_at"],
    )
    op.create_index(
        "ix_evidence_archives_camera_created", "evidence_archives", ["camera_id", "created_at"]
    )


def downgrade() -> None:
    op.drop_index("ix_evidence_archives_camera_created", table_name="evidence_archives")
    op.drop_index("ix_evidence_archives_organization_created", table_name="evidence_archives")
    op.drop_table("evidence_archives")
    op.drop_index("ix_recording_thumbnails_edge_status", table_name="recording_thumbnails")
    op.drop_index("ix_recording_thumbnails_camera_bucket", table_name="recording_thumbnails")
    op.drop_table("recording_thumbnails")
    op.drop_index(
        "ix_recording_playback_jobs_organization_created", table_name="recording_playback_jobs"
    )
    op.drop_index("ix_recording_playback_jobs_edge_status", table_name="recording_playback_jobs")
    op.drop_table("recording_playback_jobs")
    op.drop_index("ix_recording_gaps_site_started", table_name="recording_gaps")
    op.drop_index("ix_recording_gaps_camera_started", table_name="recording_gaps")
    op.drop_table("recording_gaps")
