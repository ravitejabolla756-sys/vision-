"""simulated events and media pipeline

Revision ID: 20250713_05
Revises: 20250713_04
Create Date: 2026-07-13 21:00:00
"""

from __future__ import annotations

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "20250713_05"
down_revision = "20250713_04"
branch_labels = None
depends_on = None

json_type = sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql")
event_status_type = sa.Enum(
    "new",
    "active",
    "acknowledged",
    "resolved",
    "false_positive",
    "archived",
    name="event_status",
).with_variant(
    postgresql.ENUM(
        "new",
        "active",
        "acknowledged",
        "resolved",
        "false_positive",
        "archived",
        name="event_status",
        create_type=False,
    ),
    "postgresql",
)
event_type = sa.Enum(
    "person",
    "intrusion",
    "crowd",
    "boundary_crossing",
    "camera_offline",
    "camera_online",
    name="event_type",
).with_variant(
    postgresql.ENUM(
        "person",
        "intrusion",
        "crowd",
        "boundary_crossing",
        "camera_offline",
        "camera_online",
        name="event_type",
        create_type=False,
    ),
    "postgresql",
)
media_type = sa.Enum("snapshot", "clip", "video_clip", name="media_type").with_variant(
    postgresql.ENUM(
        "snapshot",
        "clip",
        "video_clip",
        name="media_type",
        create_type=False,
    ),
    "postgresql",
)
media_upload_status = sa.Enum(
    "pending",
    "uploaded",
    "failed",
    "expired",
    name="media_upload_status",
).with_variant(
    postgresql.ENUM(
        "pending",
        "uploaded",
        "failed",
        "expired",
        name="media_upload_status",
        create_type=False,
    ),
    "postgresql",
)
event_action_type = sa.Enum(
    "acknowledged",
    "resolved",
    "marked_false_positive",
    name="event_action_type",
).with_variant(
    postgresql.ENUM(
        "acknowledged",
        "resolved",
        "marked_false_positive",
        name="event_action_type",
        create_type=False,
    ),
    "postgresql",
)


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute("ALTER TYPE event_type ADD VALUE IF NOT EXISTS 'boundary_crossing'")
        op.execute("ALTER TYPE event_status ADD VALUE IF NOT EXISTS 'new'")
        op.execute("ALTER TYPE media_type ADD VALUE IF NOT EXISTS 'clip'")
        postgresql.ENUM(
            "pending",
            "uploaded",
            "failed",
            "expired",
            name="media_upload_status",
        ).create(bind, checkfirst=True)
        postgresql.ENUM(
            "acknowledged",
            "resolved",
            "marked_false_positive",
            name="event_action_type",
        ).create(bind, checkfirst=True)

    with op.batch_alter_table("events") as batch_op:
        batch_op.add_column(sa.Column("edge_device_id", sa.Uuid(), nullable=True))
        batch_op.add_column(sa.Column("edge_detected_at", sa.DateTime(timezone=True)))
        batch_op.add_column(sa.Column("person_count", sa.Integer()))
        batch_op.add_column(
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now())
        )
        batch_op.create_foreign_key(
            op.f("fk_events_edge_device_id_edge_devices"),
            "edge_devices",
            ["edge_device_id"],
            ["id"],
            ondelete="CASCADE",
        )
        batch_op.create_unique_constraint(
            "uq_events_edge_device_event",
            ["edge_device_id", "edge_event_id"],
        )
        batch_op.create_check_constraint(
            op.f("ck_events_person_count_nonnegative"),
            "person_count IS NULL OR person_count >= 0",
        )

    with op.batch_alter_table("event_media") as batch_op:
        batch_op.add_column(sa.Column("organization_id", sa.Uuid(), nullable=True))
        batch_op.add_column(sa.Column("content_type", sa.String(length=120)))
        batch_op.add_column(sa.Column("expected_size_bytes", sa.BigInteger()))
        batch_op.add_column(sa.Column("actual_size_bytes", sa.BigInteger()))
        batch_op.add_column(
            sa.Column(
                "upload_status",
                media_upload_status,
                server_default="pending",
                nullable=False,
            )
        )
        batch_op.add_column(sa.Column("uploaded_at", sa.DateTime(timezone=True)))
        batch_op.add_column(sa.Column("retention_expires_at", sa.DateTime(timezone=True)))
        batch_op.add_column(
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now())
        )
        batch_op.create_foreign_key(
            op.f("fk_event_media_organization_id_organizations"),
            "organizations",
            ["organization_id"],
            ["id"],
            ondelete="CASCADE",
        )
        batch_op.create_index(
            "ix_event_media_organization_event",
            ["organization_id", "event_id"],
        )
        batch_op.create_index(
            "ix_event_media_retention_expires_at",
            ["retention_expires_at"],
        )

    op.execute(
        """
        UPDATE event_media
        SET organization_id = (
            SELECT events.organization_id
            FROM events
            WHERE events.id = event_media.event_id
        )
        WHERE organization_id IS NULL
        """
    )
    with op.batch_alter_table("event_media") as batch_op:
        batch_op.alter_column("organization_id", existing_type=sa.Uuid(), nullable=False)

    op.create_table(
        "event_actions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("event_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("action", event_action_type, nullable=False),
        sa.Column("reason_code", sa.String(length=100)),
        sa.Column("note", sa.String(length=500)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["event_id"],
            ["events.id"],
            ondelete="CASCADE",
            name=op.f("fk_event_actions_event_id_events"),
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            ondelete="CASCADE",
            name=op.f("fk_event_actions_organization_id_organizations"),
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            ondelete="RESTRICT",
            name=op.f("fk_event_actions_user_id_users"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_event_actions")),
    )
    op.create_index(
        "ix_event_actions_organization_event",
        "event_actions",
        ["organization_id", "event_id"],
    )
    op.create_index("ix_event_actions_user_created_at", "event_actions", ["user_id", "created_at"])


def downgrade() -> None:
    op.drop_index("ix_event_actions_user_created_at", table_name="event_actions")
    op.drop_index("ix_event_actions_organization_event", table_name="event_actions")
    op.drop_table("event_actions")

    with op.batch_alter_table("event_media") as batch_op:
        batch_op.drop_index("ix_event_media_retention_expires_at")
        batch_op.drop_index("ix_event_media_organization_event")
        batch_op.drop_constraint(
            op.f("fk_event_media_organization_id_organizations"), type_="foreignkey"
        )
        for column_name in (
            "updated_at",
            "retention_expires_at",
            "uploaded_at",
            "upload_status",
            "actual_size_bytes",
            "expected_size_bytes",
            "content_type",
            "organization_id",
        ):
            batch_op.drop_column(column_name)

    with op.batch_alter_table("events") as batch_op:
        batch_op.drop_constraint(op.f("ck_events_person_count_nonnegative"), type_="check")
        batch_op.drop_constraint("uq_events_edge_device_event", type_="unique")
        batch_op.drop_constraint(op.f("fk_events_edge_device_id_edge_devices"), type_="foreignkey")
        for column_name in ("updated_at", "person_count", "edge_detected_at", "edge_device_id"):
            batch_op.drop_column(column_name)

    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        postgresql.ENUM(name="event_action_type").drop(bind, checkfirst=True)
        postgresql.ENUM(name="media_upload_status").drop(bind, checkfirst=True)
