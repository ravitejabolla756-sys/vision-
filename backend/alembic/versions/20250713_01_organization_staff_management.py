"""organization and staff management

Revision ID: 20250713_01
Revises: 20250706_01
Create Date: 2026-07-13 00:00:00
"""

from __future__ import annotations

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "20250713_01"
down_revision = "20250706_01"
branch_labels = None
depends_on = None


def _user_role_type() -> sa.types.TypeEngine[object]:
    bind = op.get_bind()
    values = ("owner", "admin", "operator", "viewer")
    if bind.dialect.name == "postgresql":
        return postgresql.ENUM(*values, name="user_role", create_type=False)
    return sa.Enum(*values, name="user_role", create_constraint=True)


def upgrade() -> None:
    op.add_column("organizations", sa.Column("address", sa.String(length=500), nullable=True))
    op.add_column(
        "organizations",
        sa.Column("language", sa.String(length=10), server_default="en", nullable=False),
    )

    op.create_table(
        "staff_invitations",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("email", sa.String(length=320), nullable=False),
        sa.Column("role", _user_role_type(), nullable=False),
        sa.Column("token_hash", sa.String(length=255), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("accepted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("invited_by_user_id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint(
            "expires_at > created_at",
            name=op.f("ck_staff_invitations_expiration_after_creation"),
        ),
        sa.ForeignKeyConstraint(
            ["invited_by_user_id"],
            ["users.id"],
            ondelete="RESTRICT",
            name=op.f("fk_staff_invitations_invited_by_user_id_users"),
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            ondelete="CASCADE",
            name=op.f("fk_staff_invitations_organization_id_organizations"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_staff_invitations")),
    )
    op.create_index(
        "ix_staff_invitations_organization_created_at",
        "staff_invitations",
        ["organization_id", "created_at"],
        unique=False,
    )
    op.create_index(
        "uq_staff_invitations_organization_email_pending",
        "staff_invitations",
        ["organization_id", "email"],
        unique=True,
        sqlite_where=sa.text("accepted_at IS NULL AND revoked_at IS NULL"),
        postgresql_where=sa.text("accepted_at IS NULL AND revoked_at IS NULL"),
    )


def downgrade() -> None:
    op.drop_index(
        "uq_staff_invitations_organization_email_pending",
        table_name="staff_invitations",
    )
    op.drop_index(
        "ix_staff_invitations_organization_created_at",
        table_name="staff_invitations",
    )
    op.drop_table("staff_invitations")
    op.drop_column("organizations", "language")
    op.drop_column("organizations", "address")
