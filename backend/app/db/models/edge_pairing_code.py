from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, String
from sqlalchemy import Uuid as SQLUuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.db.mixins import TimestampMixin, UUIDPrimaryKeyMixin


class EdgePairingCode(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "edge_pairing_codes"
    __table_args__ = (
        CheckConstraint("expires_at > created_at", name="expiration_after_creation"),
        Index(
            "ix_edge_pairing_codes_organization_created_at",
            "organization_id",
            "created_at",
        ),
        Index("ix_edge_pairing_codes_expires_at", "expires_at"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    code_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    created_by_user_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    organization = relationship("Organization")
    created_by_user = relationship("User", foreign_keys=[created_by_user_id])
