"""Activate safe Vision OS v2 Gate 2A recording metadata.

Revision ID: 20260729_03
Revises: 20260729_02
Create Date: 2026-07-29 22:00:00
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "20260729_03"
down_revision = "20260729_02"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("recording_segments") as batch_op:
        # Nullable preserves backward compatibility for any Gate 1 contract-only rows.
        # The Gate 2A ingestion service requires every field for newly accepted segments.
        batch_op.add_column(sa.Column("site_id", sa.Uuid()))
        batch_op.add_column(sa.Column("duration_ms", sa.Integer()))
        batch_op.add_column(sa.Column("codec", sa.String(50)))
        batch_op.add_column(sa.Column("container", sa.String(50)))
        batch_op.add_column(sa.Column("width", sa.Integer()))
        batch_op.add_column(sa.Column("height", sa.Integer()))
        batch_op.add_column(sa.Column("edge_locator", sa.String(255)))
        batch_op.create_foreign_key(
            op.f("fk_recording_segments_site_id_sites"),
            "sites",
            ["site_id"],
            ["id"],
            ondelete="CASCADE",
        )
        batch_op.create_check_constraint(
            op.f("ck_recording_segments_recording_segment_duration"),
            "duration_ms IS NULL OR duration_ms > 0",
        )
        batch_op.create_check_constraint(
            op.f("ck_recording_segments_recording_segment_resolution"),
            "(width IS NULL AND height IS NULL) OR (width > 0 AND height > 0)",
        )
        batch_op.create_check_constraint(
            op.f("ck_recording_segments_recording_segment_checksum"),
            "checksum_sha256 IS NULL OR length(checksum_sha256) = 64",
        )
        batch_op.create_unique_constraint(
            op.f("uq_recording_segments_edge_locator"),
            ["organization_id", "edge_device_id", "edge_locator"],
        )
    op.create_index(
        "ix_recording_segments_site_started",
        "recording_segments",
        ["organization_id", "site_id", "started_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_recording_segments_site_started", table_name="recording_segments")
    with op.batch_alter_table("recording_segments") as batch_op:
        batch_op.drop_constraint(
            op.f("uq_recording_segments_edge_locator"),
            type_="unique",
        )
        batch_op.drop_constraint(
            op.f("ck_recording_segments_recording_segment_checksum"),
            type_="check",
        )
        batch_op.drop_constraint(
            op.f("ck_recording_segments_recording_segment_resolution"),
            type_="check",
        )
        batch_op.drop_constraint(
            op.f("ck_recording_segments_recording_segment_duration"),
            type_="check",
        )
        batch_op.drop_constraint(
            op.f("fk_recording_segments_site_id_sites"),
            type_="foreignkey",
        )
        for column_name in (
            "edge_locator",
            "height",
            "width",
            "container",
            "codec",
            "duration_ms",
            "site_id",
        ):
            batch_op.drop_column(column_name)
