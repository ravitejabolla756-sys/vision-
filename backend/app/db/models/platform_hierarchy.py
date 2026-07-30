from __future__ import annotations

import uuid

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy import Uuid as SQLUuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.db.mixins import SoftDeleteMixin, TimestampMixin, UUIDPrimaryKeyMixin


class Building(UUIDPrimaryKeyMixin, TimestampMixin, SoftDeleteMixin, Base):
    __tablename__ = "buildings"
    __table_args__ = (
        UniqueConstraint("organization_id", "site_id", "name", name="uq_buildings_site_name"),
        Index("ix_buildings_organization_site", "organization_id", "site_id"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    site_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("sites.id", ondelete="CASCADE"), nullable=False
    )
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        SQLUuid, ForeignKey("users.id", ondelete="SET NULL")
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    code: Mapped[str | None] = mapped_column(String(80))
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, server_default="1", nullable=False)

    organization = relationship("Organization")
    site = relationship("Site")
    created_by_user = relationship("User")
    floors = relationship("Floor", back_populates="building", cascade="all, delete-orphan")
    areas = relationship("Area", back_populates="building")


class Floor(UUIDPrimaryKeyMixin, TimestampMixin, SoftDeleteMixin, Base):
    __tablename__ = "floors"
    __table_args__ = (
        UniqueConstraint("organization_id", "building_id", "name", name="uq_floors_building_name"),
        Index("ix_floors_organization_site", "organization_id", "site_id"),
        Index("ix_floors_building_sort", "building_id", "sort_order"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    site_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("sites.id", ondelete="CASCADE"), nullable=False
    )
    building_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("buildings.id", ondelete="CASCADE"), nullable=False
    )
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        SQLUuid, ForeignKey("users.id", ondelete="SET NULL")
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    level_label: Mapped[str | None] = mapped_column(String(80))
    sort_order: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, server_default="1", nullable=False)

    organization = relationship("Organization")
    site = relationship("Site")
    building = relationship("Building", back_populates="floors")
    created_by_user = relationship("User")
    areas = relationship("Area", back_populates="floor")


class Area(UUIDPrimaryKeyMixin, TimestampMixin, SoftDeleteMixin, Base):
    __tablename__ = "areas"
    __table_args__ = (
        UniqueConstraint("organization_id", "site_id", "name", name="uq_areas_site_name"),
        CheckConstraint(
            "floor_id IS NULL OR building_id IS NOT NULL",
            name="area_floor_requires_building",
        ),
        Index("ix_areas_organization_site", "organization_id", "site_id"),
        Index("ix_areas_floor", "floor_id"),
        Index("ix_areas_parent", "parent_area_id"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    site_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("sites.id", ondelete="CASCADE"), nullable=False
    )
    building_id: Mapped[uuid.UUID | None] = mapped_column(
        SQLUuid, ForeignKey("buildings.id", ondelete="CASCADE")
    )
    floor_id: Mapped[uuid.UUID | None] = mapped_column(
        SQLUuid, ForeignKey("floors.id", ondelete="CASCADE")
    )
    parent_area_id: Mapped[uuid.UUID | None] = mapped_column(
        SQLUuid, ForeignKey("areas.id", ondelete="CASCADE")
    )
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        SQLUuid, ForeignKey("users.id", ondelete="SET NULL")
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    area_type: Mapped[str] = mapped_column(
        String(80), default="general", server_default="general", nullable=False
    )
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, server_default="1", nullable=False)

    organization = relationship("Organization")
    site = relationship("Site")
    building = relationship("Building", back_populates="areas")
    floor = relationship("Floor", back_populates="areas")
    parent = relationship("Area", remote_side="Area.id")
    created_by_user = relationship("User")
