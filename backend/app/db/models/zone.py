from __future__ import annotations

import uuid

from sqlalchemy import Boolean, Enum, ForeignKey, Index, Integer, String
from sqlalchemy import Uuid as SQLUuid
from sqlalchemy.orm import Mapped, mapped_column, relationship, validates

from app.db.base import Base
from app.db.enums import ZoneType
from app.db.mixins import SoftDeleteMixin, TimestampMixin, UUIDPrimaryKeyMixin
from app.db.types import JSON_VARIANT, enum_values
from app.db.validators import validate_normalized_polygon


class Zone(UUIDPrimaryKeyMixin, TimestampMixin, SoftDeleteMixin, Base):
    __tablename__ = "zones"
    __table_args__ = (Index("ix_zones_organization_camera", "organization_id", "camera_id"),)

    organization_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    camera_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("cameras.id", ondelete="CASCADE"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    zone_type: Mapped[ZoneType] = mapped_column(
        Enum(ZoneType, name="zone_type", values_callable=enum_values), nullable=False
    )
    normalized_polygon: Mapped[list[dict[str, float]]] = mapped_column(JSON_VARIANT, nullable=False)
    intrusion_enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    crowd_enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    crowd_threshold: Mapped[int | None] = mapped_column(Integer)
    schedule_config: Mapped[dict[str, object] | None] = mapped_column(JSON_VARIANT)

    organization = relationship("Organization", back_populates="zones")
    camera = relationship("Camera", back_populates="zones")
    events = relationship("Event", back_populates="zone")
    metric_buckets = relationship("MetricBucket", back_populates="zone")
    alert_rule_links = relationship("AlertRuleZone", back_populates="zone")

    @validates("normalized_polygon")
    def _validate_polygon(self, _: str, value: object) -> list[dict[str, float]]:
        return validate_normalized_polygon(value)
