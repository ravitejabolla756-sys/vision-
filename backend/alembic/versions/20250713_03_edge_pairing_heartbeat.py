"""edge pairing and heartbeat

Revision ID: 20250713_03
Revises: 20250713_02
Create Date: 2026-07-13 12:00:00
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "20250713_03"
down_revision = "20250713_02"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "edge_pairing_codes",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("code_hash", sa.String(length=255), nullable=False),
        sa.Column("created_by_user_id", sa.Uuid(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint(
            "expires_at > created_at",
            name=op.f("ck_edge_pairing_codes_expiration_after_creation"),
        ),
        sa.ForeignKeyConstraint(
            ["created_by_user_id"],
            ["users.id"],
            ondelete="RESTRICT",
            name=op.f("fk_edge_pairing_codes_created_by_user_id_users"),
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            ondelete="CASCADE",
            name=op.f("fk_edge_pairing_codes_organization_id_organizations"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_edge_pairing_codes")),
    )
    op.create_index(
        "ix_edge_pairing_codes_expires_at",
        "edge_pairing_codes",
        ["expires_at"],
        unique=False,
    )
    op.create_index(
        "ix_edge_pairing_codes_organization_created_at",
        "edge_pairing_codes",
        ["organization_id", "created_at"],
        unique=False,
    )

    with op.batch_alter_table("edge_devices") as batch_op:
        batch_op.add_column(
            sa.Column("credential_version", sa.Integer(), server_default="0", nullable=False)
        )
        batch_op.add_column(sa.Column("platform", sa.String(length=100), nullable=True))
        batch_op.add_column(sa.Column("hostname", sa.String(length=255), nullable=True))
        batch_op.add_column(sa.Column("last_ip_address", sa.String(length=45), nullable=True))
        batch_op.add_column(sa.Column("uptime_seconds", sa.BigInteger(), nullable=True))
        batch_op.add_column(sa.Column("queue_depth", sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column("health_status", sa.String(length=20), nullable=True))
        batch_op.add_column(sa.Column("paired_by_user_id", sa.Uuid(), nullable=True))
        batch_op.add_column(sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True))
        batch_op.create_check_constraint(
            op.f("ck_edge_devices_credential_version_nonnegative"),
            "credential_version >= 0",
        )
        batch_op.create_check_constraint(
            op.f("ck_edge_devices_queue_depth_nonnegative"),
            "queue_depth IS NULL OR queue_depth >= 0",
        )
        batch_op.create_check_constraint(
            op.f("ck_edge_devices_uptime_seconds_nonnegative"),
            "uptime_seconds IS NULL OR uptime_seconds >= 0",
        )
        batch_op.create_foreign_key(
            op.f("fk_edge_devices_paired_by_user_id_users"),
            "users",
            ["paired_by_user_id"],
            ["id"],
            ondelete="SET NULL",
        )


def downgrade() -> None:
    with op.batch_alter_table("edge_devices") as batch_op:
        batch_op.drop_constraint(
            op.f("fk_edge_devices_paired_by_user_id_users"), type_="foreignkey"
        )
        batch_op.drop_constraint(op.f("ck_edge_devices_uptime_seconds_nonnegative"), type_="check")
        batch_op.drop_constraint(op.f("ck_edge_devices_queue_depth_nonnegative"), type_="check")
        batch_op.drop_constraint(
            op.f("ck_edge_devices_credential_version_nonnegative"), type_="check"
        )
        for column_name in (
            "revoked_at",
            "paired_by_user_id",
            "health_status",
            "queue_depth",
            "uptime_seconds",
            "last_ip_address",
            "hostname",
            "platform",
            "credential_version",
        ):
            batch_op.drop_column(column_name)

    op.drop_index("ix_edge_pairing_codes_organization_created_at", table_name="edge_pairing_codes")
    op.drop_index("ix_edge_pairing_codes_expires_at", table_name="edge_pairing_codes")
    op.drop_table("edge_pairing_codes")
