"""anonymous campus metrics

Revision ID: 20250713_07
Revises: 20250713_06
Create Date: 2026-07-13 23:45:00
"""

from __future__ import annotations

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "20250713_07"
down_revision = "20250713_06"
branch_labels = None
depends_on = None


metric_type = sa.Enum("occupancy", "entries", "exits", name="metric_type").with_variant(
    postgresql.ENUM("occupancy", "entries", "exits", name="metric_type", create_type=False),
    "postgresql",
)


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        postgresql.ENUM("occupancy", "entries", "exits", name="metric_type").create(
            bind, checkfirst=True
        )

    op.create_table(
        "metric_buckets",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("edge_device_id", sa.Uuid(), nullable=False),
        sa.Column("camera_id", sa.Uuid(), nullable=False),
        sa.Column("zone_id", sa.Uuid(), nullable=True),
        sa.Column("metric_type", metric_type, nullable=False),
        sa.Column("bucket_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("bucket_seconds", sa.Integer(), nullable=False),
        sa.Column("value", sa.Integer(), nullable=False),
        sa.Column("minimum_value", sa.Integer(), nullable=True),
        sa.Column("maximum_value", sa.Integer(), nullable=True),
        sa.Column("last_value", sa.Integer(), nullable=True),
        sa.Column("sample_count", sa.Integer(), nullable=False),
        sa.Column("edge_idempotency_key", sa.String(length=255), nullable=False),
        sa.Column("logical_key", sa.String(length=255), nullable=False),
        sa.Column("payload_hash", sa.String(length=64), nullable=False),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("rolled_up_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint(
            "bucket_seconds > 0", name=op.f("ck_metric_buckets_metric_bucket_seconds_positive")
        ),
        sa.CheckConstraint("value >= 0", name=op.f("ck_metric_buckets_metric_value_nonnegative")),
        sa.CheckConstraint(
            "sample_count > 0", name=op.f("ck_metric_buckets_metric_sample_count_positive")
        ),
        sa.CheckConstraint(
            "minimum_value IS NULL OR minimum_value >= 0",
            name=op.f("ck_metric_buckets_metric_minimum_nonnegative"),
        ),
        sa.CheckConstraint(
            "maximum_value IS NULL OR maximum_value >= 0",
            name=op.f("ck_metric_buckets_metric_maximum_nonnegative"),
        ),
        sa.CheckConstraint(
            "last_value IS NULL OR last_value >= 0",
            name=op.f("ck_metric_buckets_metric_last_nonnegative"),
        ),
        sa.CheckConstraint(
            "minimum_value IS NULL OR maximum_value IS NULL OR minimum_value <= maximum_value",
            name=op.f("ck_metric_buckets_metric_minimum_lte_maximum"),
        ),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["edge_device_id"], ["edge_devices.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["camera_id"], ["cameras.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["zone_id"], ["zones.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_metric_buckets")),
    )
    op.create_index(
        "uq_metric_buckets_edge_idempotency",
        "metric_buckets",
        ["edge_device_id", "edge_idempotency_key"],
        unique=True,
    )
    op.create_index(
        "uq_metric_buckets_logical_bucket",
        "metric_buckets",
        ["edge_device_id", "logical_key"],
        unique=True,
    )
    op.create_index(
        "ix_metric_buckets_org_time", "metric_buckets", ["organization_id", "bucket_start"]
    )
    op.create_index(
        "ix_metric_buckets_source_type_time",
        "metric_buckets",
        ["organization_id", "camera_id", "zone_id", "metric_type", "bucket_start"],
    )

    op.create_table(
        "metric_daily_rollups",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("camera_id", sa.Uuid(), nullable=False),
        sa.Column("zone_id", sa.Uuid(), nullable=True),
        sa.Column("metric_type", metric_type, nullable=False),
        sa.Column("local_date", sa.Date(), nullable=False),
        sa.Column("timezone", sa.String(length=64), nullable=False),
        sa.Column("average_value", sa.Integer(), nullable=True),
        sa.Column("peak_value", sa.Integer(), nullable=True),
        sa.Column("latest_value", sa.Integer(), nullable=True),
        sa.Column("total_value", sa.Integer(), nullable=True),
        sa.Column("sample_count", sa.Integer(), nullable=False),
        sa.Column("bucket_count", sa.Integer(), nullable=False),
        sa.Column("first_bucket_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_bucket_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("generated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["camera_id"], ["cameras.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["zone_id"], ["zones.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_metric_daily_rollups")),
    )
    op.create_index(
        "uq_metric_daily_rollups_logical",
        "metric_daily_rollups",
        ["organization_id", "camera_id", "zone_id", "metric_type", "local_date", "timezone"],
        unique=True,
    )
    op.create_index(
        "ix_metric_daily_rollups_org_date",
        "metric_daily_rollups",
        ["organization_id", "local_date"],
    )

    op.create_table(
        "metric_dirty_days",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("local_date", sa.Date(), nullable=False),
        sa.Column("timezone", sa.String(length=64), nullable=False),
        sa.Column("next_attempt_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("locked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("locked_by", sa.String(length=100), nullable=True),
        sa.Column("processed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("attempt_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("last_error_code", sa.String(length=100), nullable=True),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_metric_dirty_days")),
    )
    op.create_index(
        "uq_metric_dirty_days_logical",
        "metric_dirty_days",
        ["organization_id", "local_date", "timezone"],
        unique=True,
    )
    op.create_index(
        "ix_metric_dirty_days_due", "metric_dirty_days", ["next_attempt_at", "locked_at"]
    )


def downgrade() -> None:
    op.drop_index("ix_metric_dirty_days_due", table_name="metric_dirty_days")
    op.drop_index("uq_metric_dirty_days_logical", table_name="metric_dirty_days")
    op.drop_table("metric_dirty_days")
    op.drop_index("ix_metric_daily_rollups_org_date", table_name="metric_daily_rollups")
    op.drop_index("uq_metric_daily_rollups_logical", table_name="metric_daily_rollups")
    op.drop_table("metric_daily_rollups")
    op.drop_index("ix_metric_buckets_source_type_time", table_name="metric_buckets")
    op.drop_index("ix_metric_buckets_org_time", table_name="metric_buckets")
    op.drop_index("uq_metric_buckets_logical_bucket", table_name="metric_buckets")
    op.drop_index("uq_metric_buckets_edge_idempotency", table_name="metric_buckets")
    op.drop_table("metric_buckets")
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        postgresql.ENUM(name="metric_type").drop(bind, checkfirst=True)
