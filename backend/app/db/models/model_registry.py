from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy import Uuid as SQLUuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.db.enums import (
    EventFeedbackCategory,
    ModelAssignmentScope,
    ModelPerformanceSource,
    ModelReleaseStatus,
    ModelRolloutMode,
)
from app.db.mixins import TimestampMixin, UUIDPrimaryKeyMixin, utcnow
from app.db.types import JSON_VARIANT, enum_values


class Site(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "sites"
    __table_args__ = (
        UniqueConstraint("organization_id", "name", name="uq_sites_organization_name"),
        Index("ix_sites_organization_created_at", "organization_id", "created_at"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    created_by_user_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )

    organization = relationship("Organization")
    created_by_user = relationship("User")


class ModelRegistryEntry(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "model_registry_entries"
    __table_args__ = (
        UniqueConstraint(
            "organization_id", "model_name", "version", name="uq_model_registry_org_name_version"
        ),
        UniqueConstraint("organization_id", "sha256", name="uq_model_registry_org_sha256"),
        CheckConstraint("length(sha256) = 64", name="model_sha256_length"),
        Index(
            "ix_model_registry_org_type_status", "organization_id", "model_type", "release_status"
        ),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    model_name: Mapped[str] = mapped_column(String(120), nullable=False)
    model_type: Mapped[str] = mapped_column(String(80), nullable=False)
    version: Mapped[str] = mapped_column(String(120), nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    runtime: Mapped[str] = mapped_column(String(80), nullable=False)
    input_shape: Mapped[list[object]] = mapped_column(JSON_VARIANT, nullable=False)
    output_contract: Mapped[dict[str, object]] = mapped_column(JSON_VARIANT, nullable=False)
    supported_classes: Mapped[list[str]] = mapped_column(JSON_VARIANT, nullable=False)
    license_name: Mapped[str] = mapped_column(String(255), nullable=False)
    dataset_version: Mapped[str] = mapped_column(String(120), nullable=False)
    evaluation_report_version: Mapped[str | None] = mapped_column(String(120))
    target_hardware: Mapped[list[str]] = mapped_column(JSON_VARIANT, nullable=False)
    release_status: Mapped[ModelReleaseStatus] = mapped_column(
        Enum(ModelReleaseStatus, name="model_release_status", values_callable=enum_values),
        default=ModelReleaseStatus.DRAFT,
        nullable=False,
    )
    created_by_user_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    approved_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        SQLUuid, ForeignKey("users.id", ondelete="SET NULL")
    )
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    created_by_user = relationship("User", foreign_keys=[created_by_user_id])
    approved_by_user = relationship("User", foreign_keys=[approved_by_user_id])
    transitions = relationship(
        "ModelReleaseTransition", back_populates="model", cascade="all, delete-orphan"
    )


class ModelReleaseTransition(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "model_release_transitions"
    __table_args__ = (
        Index(
            "ix_model_release_transitions_org_model_created",
            "organization_id",
            "model_id",
            "created_at",
        ),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    model_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("model_registry_entries.id", ondelete="CASCADE"), nullable=False
    )
    from_status: Mapped[ModelReleaseStatus] = mapped_column(
        Enum(ModelReleaseStatus, name="model_release_status", values_callable=enum_values),
        nullable=False,
    )
    to_status: Mapped[ModelReleaseStatus] = mapped_column(
        Enum(ModelReleaseStatus, name="model_release_status", values_callable=enum_values),
        nullable=False,
    )
    changed_by_user_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    evaluation_evidence: Mapped[dict[str, object] | None] = mapped_column(JSON_VARIANT)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )

    model = relationship("ModelRegistryEntry", back_populates="transitions")
    changed_by_user = relationship("User")


class ModelDeploymentAssignment(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "model_deployment_assignments"
    __table_args__ = (
        Index(
            "ix_model_assignments_org_active_pack", "organization_id", "is_active", "detection_pack"
        ),
        Index("ix_model_assignments_edge_active", "edge_device_id", "is_active"),
        Index("ix_model_assignments_camera_active", "camera_id", "is_active"),
        CheckConstraint(
            "(scope = 'organization' AND site_id IS NULL "
            "AND edge_device_id IS NULL AND camera_id IS NULL) OR "
            "(scope = 'site' AND site_id IS NOT NULL "
            "AND edge_device_id IS NULL AND camera_id IS NULL) OR "
            "(scope = 'edge_device' AND site_id IS NULL "
            "AND edge_device_id IS NOT NULL AND camera_id IS NULL) OR "
            "(scope = 'camera' AND site_id IS NULL "
            "AND edge_device_id IS NULL AND camera_id IS NOT NULL)",
            name="model_assignment_scope_target",
        ),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    model_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("model_registry_entries.id", ondelete="RESTRICT"), nullable=False
    )
    detection_pack: Mapped[str] = mapped_column(String(80), nullable=False)
    scope: Mapped[ModelAssignmentScope] = mapped_column(
        Enum(ModelAssignmentScope, name="model_assignment_scope", values_callable=enum_values),
        nullable=False,
    )
    rollout_mode: Mapped[ModelRolloutMode] = mapped_column(
        Enum(ModelRolloutMode, name="model_rollout_mode", values_callable=enum_values),
        nullable=False,
    )
    site_id: Mapped[uuid.UUID | None] = mapped_column(
        SQLUuid, ForeignKey("sites.id", ondelete="CASCADE")
    )
    edge_device_id: Mapped[uuid.UUID | None] = mapped_column(
        SQLUuid, ForeignKey("edge_devices.id", ondelete="CASCADE")
    )
    camera_id: Mapped[uuid.UUID | None] = mapped_column(
        SQLUuid, ForeignKey("cameras.id", ondelete="CASCADE")
    )
    assigned_by_user_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    supersedes_assignment_id: Mapped[uuid.UUID | None] = mapped_column(
        SQLUuid, ForeignKey("model_deployment_assignments.id", ondelete="SET NULL")
    )
    rollback_of_assignment_id: Mapped[uuid.UUID | None] = mapped_column(
        SQLUuid, ForeignKey("model_deployment_assignments.id", ondelete="SET NULL")
    )
    deactivated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    rolled_back_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    rolled_back_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        SQLUuid, ForeignKey("users.id", ondelete="SET NULL")
    )

    model = relationship("ModelRegistryEntry")
    site = relationship("Site")
    edge_device = relationship("EdgeDevice")
    camera = relationship("Camera")
    assigned_by_user = relationship("User", foreign_keys=[assigned_by_user_id])
    rolled_back_by_user = relationship("User", foreign_keys=[rolled_back_by_user_id])


class ModelPerformanceReport(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "model_performance_reports"
    __table_args__ = (
        UniqueConstraint(
            "organization_id", "source_report_id", name="uq_model_performance_org_source_report"
        ),
        Index("ix_model_performance_org_model_window", "organization_id", "model_id", "window_end"),
        CheckConstraint(
            "precision IS NULL OR (precision >= 0 AND precision <= 1)",
            name="model_performance_precision_range",
        ),
        CheckConstraint(
            "recall IS NULL OR (recall >= 0 AND recall <= 1)", name="model_performance_recall_range"
        ),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    source_report_id: Mapped[str] = mapped_column(String(160), nullable=False)
    model_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("model_registry_entries.id", ondelete="CASCADE"), nullable=False
    )
    comparison_model_id: Mapped[uuid.UUID | None] = mapped_column(
        SQLUuid, ForeignKey("model_registry_entries.id", ondelete="SET NULL")
    )
    assignment_id: Mapped[uuid.UUID | None] = mapped_column(
        SQLUuid, ForeignKey("model_deployment_assignments.id", ondelete="SET NULL")
    )
    camera_id: Mapped[uuid.UUID | None] = mapped_column(
        SQLUuid, ForeignKey("cameras.id", ondelete="SET NULL")
    )
    edge_device_id: Mapped[uuid.UUID | None] = mapped_column(
        SQLUuid, ForeignKey("edge_devices.id", ondelete="SET NULL")
    )
    source: Mapped[ModelPerformanceSource] = mapped_column(
        Enum(ModelPerformanceSource, name="model_performance_source", values_callable=enum_values),
        nullable=False,
    )
    window_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    window_end: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    labelled_sample_count: Mapped[int | None] = mapped_column(Integer)
    camera_count: Mapped[int] = mapped_column(Integer, nullable=False)
    camera_hours: Mapped[float | None] = mapped_column(Float)
    precision: Mapped[float | None] = mapped_column(Float)
    recall: Mapped[float | None] = mapped_column(Float)
    count_mae: Mapped[float | None] = mapped_column(Float)
    false_alerts_per_camera_hour: Mapped[float | None] = mapped_column(Float)
    event_delay_ms: Mapped[float | None] = mapped_column(Float)
    inference_latency_ms: Mapped[float | None] = mapped_column(Float)
    hardware: Mapped[dict[str, object]] = mapped_column(JSON_VARIANT, nullable=False)
    feedback_distribution: Mapped[dict[str, int] | None] = mapped_column(JSON_VARIANT)
    regression_metrics: Mapped[dict[str, float] | None] = mapped_column(JSON_VARIANT)

    model = relationship("ModelRegistryEntry", foreign_keys=[model_id])
    comparison_model = relationship("ModelRegistryEntry", foreign_keys=[comparison_model_id])
    assignment = relationship("ModelDeploymentAssignment")
    camera = relationship("Camera")
    edge_device = relationship("EdgeDevice")


class EventFeedback(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "event_feedback"
    __table_args__ = (
        UniqueConstraint(
            "organization_id", "event_id", "user_id", name="uq_event_feedback_org_event_user"
        ),
        Index("ix_event_feedback_org_model_created", "organization_id", "model_id", "created_at"),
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
    model_id: Mapped[uuid.UUID | None] = mapped_column(
        SQLUuid, ForeignKey("model_registry_entries.id", ondelete="SET NULL")
    )
    assignment_id: Mapped[uuid.UUID | None] = mapped_column(
        SQLUuid, ForeignKey("model_deployment_assignments.id", ondelete="SET NULL")
    )
    category: Mapped[EventFeedbackCategory] = mapped_column(
        Enum(EventFeedbackCategory, name="event_feedback_category", values_callable=enum_values),
        nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )

    event = relationship("Event", back_populates="feedback_items")
    user = relationship("User")
    model = relationship("ModelRegistryEntry")
    assignment = relationship("ModelDeploymentAssignment")
