from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import DateTime, Enum, ForeignKey, Index, String
from sqlalchemy import Uuid as SQLUuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.db.enums import EventActionType
from app.db.mixins import UUIDPrimaryKeyMixin, utcnow
from app.db.types import enum_values


class EventAction(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "event_actions"
    __table_args__ = (
        Index("ix_event_actions_organization_event", "organization_id", "event_id"),
        Index("ix_event_actions_user_created_at", "user_id", "created_at"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    event_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("events.id", ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    action: Mapped[EventActionType] = mapped_column(
        Enum(EventActionType, name="event_action_type", values_callable=enum_values),
        nullable=False,
    )
    reason_code: Mapped[str | None] = mapped_column(String(100))
    note: Mapped[str | None] = mapped_column(String(500))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )

    organization = relationship("Organization")
    event = relationship("Event", back_populates="actions")
    user = relationship("User")
