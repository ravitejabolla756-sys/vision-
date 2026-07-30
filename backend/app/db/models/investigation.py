from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
)
from sqlalchemy import Uuid as SQLUuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.db.mixins import SoftDeleteMixin, TimestampMixin, UUIDPrimaryKeyMixin
from app.db.types import JSON_VARIANT


class SearchJob(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "search_jobs"
    __table_args__ = (
        CheckConstraint(
            "status IN ('queued', 'running', 'completed', 'failed', 'cancelled')",
            name="search_job_status",
        ),
        CheckConstraint("result_count >= 0", name="search_job_result_count"),
        Index("ix_search_jobs_organization_created", "organization_id", "created_at"),
        Index("ix_search_jobs_requester_created", "requested_by_user_id", "created_at"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    requested_by_user_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    query_text: Mapped[str | None] = mapped_column(String(1000))
    structured_filters: Mapped[dict[str, object]] = mapped_column(JSON_VARIANT, nullable=False)
    interpreted_filters: Mapped[dict[str, object] | None] = mapped_column(JSON_VARIANT)
    status: Mapped[str] = mapped_column(
        String(32), default="queued", server_default="queued", nullable=False
    )
    result_count: Mapped[int] = mapped_column(
        Integer, default=0, server_default="0", nullable=False
    )
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    error_code: Mapped[str | None] = mapped_column(String(100))
    failed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    organization = relationship("Organization")
    requested_by_user = relationship("User")
    results = relationship("SearchResult", back_populates="job", cascade="all, delete-orphan")


class SearchResult(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "search_results"
    __table_args__ = (
        CheckConstraint(
            "model_score IS NULL OR (model_score >= 0 AND model_score <= 1)",
            name="search_result_model_score",
        ),
        CheckConstraint(
            "(evidence_kind = 'event' AND event_id IS NOT NULL "
            "AND clip_id IS NULL AND recording_segment_id IS NULL) OR "
            "(evidence_kind = 'clip' AND event_id IS NULL "
            "AND clip_id IS NOT NULL AND recording_segment_id IS NULL) OR "
            "(evidence_kind = 'recording_segment' AND event_id IS NULL "
            "AND clip_id IS NULL AND recording_segment_id IS NOT NULL)",
            name="search_result_reference_matches_kind",
        ),
        Index("ix_search_results_job_rank", "search_job_id", "rank"),
        Index("ix_search_results_organization_occurred", "organization_id", "occurred_at"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    search_job_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("search_jobs.id", ondelete="CASCADE"), nullable=False
    )
    camera_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("cameras.id", ondelete="CASCADE"), nullable=False
    )
    event_id: Mapped[uuid.UUID | None] = mapped_column(
        SQLUuid, ForeignKey("events.id", ondelete="SET NULL")
    )
    clip_id: Mapped[uuid.UUID | None] = mapped_column(
        SQLUuid, ForeignKey("clips.id", ondelete="SET NULL")
    )
    recording_segment_id: Mapped[uuid.UUID | None] = mapped_column(
        SQLUuid, ForeignKey("recording_segments.id", ondelete="SET NULL")
    )
    evidence_kind: Mapped[str] = mapped_column(String(32), nullable=False)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    rank: Mapped[int] = mapped_column(Integer, nullable=False)
    model_score: Mapped[float | None] = mapped_column(Float)
    match_summary: Mapped[dict[str, object]] = mapped_column(JSON_VARIANT, nullable=False)

    organization = relationship("Organization")
    job = relationship("SearchJob", back_populates="results")
    camera = relationship("Camera")
    event = relationship("Event")
    clip = relationship("Clip")
    recording_segment = relationship("RecordingSegment")


class MonitoringAgent(UUIDPrimaryKeyMixin, TimestampMixin, SoftDeleteMixin, Base):
    __tablename__ = "monitoring_agents"
    __table_args__ = (
        Index("ix_monitoring_agents_organization_status", "organization_id", "status"),
        Index("ix_monitoring_agents_organization_name", "organization_id", "name"),
        CheckConstraint(
            "status IN ('draft', 'evaluated', 'active', 'paused', 'deprecated')",
            name="monitoring_agent_status",
        ),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    created_by_user_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    intent: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(
        String(32), default="draft", server_default="draft", nullable=False
    )

    organization = relationship("Organization")
    created_by_user = relationship("User")
    versions = relationship(
        "MonitoringAgentVersion", back_populates="agent", cascade="all, delete-orphan"
    )


class MonitoringAgentVersion(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "monitoring_agent_versions"
    __table_args__ = (
        CheckConstraint("version_number > 0", name="monitoring_agent_version_positive"),
        CheckConstraint(
            "evaluation_status IN ('not_evaluated', 'passed', 'failed', 'expired')",
            name="monitoring_agent_evaluation_status",
        ),
        Index(
            "uq_monitoring_agent_versions_number",
            "agent_id",
            "version_number",
            unique=True,
        ),
        Index(
            "ix_monitoring_agent_versions_organization_capability",
            "organization_id",
            "capability",
        ),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    agent_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("monitoring_agents.id", ondelete="CASCADE"), nullable=False
    )
    created_by_user_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    capability: Mapped[str] = mapped_column(String(120), nullable=False)
    rule_config: Mapped[dict[str, object]] = mapped_column(JSON_VARIANT, nullable=False)
    provider_requirements: Mapped[dict[str, object]] = mapped_column(JSON_VARIANT, nullable=False)
    evidence_pre_seconds: Mapped[int] = mapped_column(
        Integer, default=5, server_default="5", nullable=False
    )
    evidence_post_seconds: Mapped[int] = mapped_column(
        Integer, default=10, server_default="10", nullable=False
    )
    evaluation_status: Mapped[str] = mapped_column(
        String(32), default="not_evaluated", server_default="not_evaluated", nullable=False
    )
    last_validated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    organization = relationship("Organization")
    agent = relationship("MonitoringAgent", back_populates="versions")
    created_by_user = relationship("User")
    assignments = relationship(
        "MonitoringAgentAssignment",
        back_populates="agent_version",
        cascade="all, delete-orphan",
    )


class MonitoringAgentAssignment(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "monitoring_agent_assignments"
    __table_args__ = (
        CheckConstraint(
            "(camera_id IS NOT NULL AND site_id IS NULL) OR "
            "(camera_id IS NULL AND site_id IS NOT NULL)",
            name="monitoring_agent_assignment_single_scope",
        ),
        CheckConstraint(
            "zone_id IS NULL OR camera_id IS NOT NULL",
            name="monitoring_agent_assignment_zone_requires_camera",
        ),
        Index(
            "ix_monitoring_agent_assignments_organization_enabled",
            "organization_id",
            "enabled",
        ),
        Index("ix_monitoring_agent_assignments_camera", "camera_id"),
        Index("ix_monitoring_agent_assignments_site", "site_id"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    agent_version_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("monitoring_agent_versions.id", ondelete="CASCADE"), nullable=False
    )
    site_id: Mapped[uuid.UUID | None] = mapped_column(
        SQLUuid, ForeignKey("sites.id", ondelete="CASCADE")
    )
    camera_id: Mapped[uuid.UUID | None] = mapped_column(
        SQLUuid, ForeignKey("cameras.id", ondelete="CASCADE")
    )
    zone_id: Mapped[uuid.UUID | None] = mapped_column(
        SQLUuid, ForeignKey("zones.id", ondelete="CASCADE")
    )
    assigned_by_user_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    schedule_config: Mapped[dict[str, object] | None] = mapped_column(JSON_VARIANT)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, server_default="1", nullable=False)

    organization = relationship("Organization")
    agent_version = relationship("MonitoringAgentVersion", back_populates="assignments")
    site = relationship("Site")
    camera = relationship("Camera")
    zone = relationship("Zone")
    assigned_by_user = relationship("User")


class Incident(UUIDPrimaryKeyMixin, TimestampMixin, SoftDeleteMixin, Base):
    __tablename__ = "incidents"
    __table_args__ = (
        CheckConstraint(
            "status IN ('open', 'acknowledged', 'investigating', 'resolved', 'closed')",
            name="incident_status",
        ),
        CheckConstraint(
            "severity IN ('low', 'medium', 'high', 'critical')",
            name="incident_severity",
        ),
        Index(
            "ix_incidents_organization_status_created", "organization_id", "status", "created_at"
        ),
        Index("ix_incidents_site_created", "site_id", "created_at"),
        Index("ix_incidents_owner_status", "owner_user_id", "status"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    site_id: Mapped[uuid.UUID | None] = mapped_column(
        SQLUuid, ForeignKey("sites.id", ondelete="SET NULL")
    )
    created_by_user_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    owner_user_id: Mapped[uuid.UUID | None] = mapped_column(
        SQLUuid, ForeignKey("users.id", ondelete="SET NULL")
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    severity: Mapped[str] = mapped_column(
        String(32), default="medium", server_default="medium", nullable=False
    )
    status: Mapped[str] = mapped_column(
        String(32), default="open", server_default="open", nullable=False
    )
    acknowledged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    organization = relationship("Organization")
    site = relationship("Site")
    created_by_user = relationship("User", foreign_keys=[created_by_user_id])
    owner_user = relationship("User", foreign_keys=[owner_user_id])
    evidence_items = relationship(
        "IncidentEvidence", back_populates="incident", cascade="all, delete-orphan"
    )


class IncidentEvidence(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "incident_evidence"
    __table_args__ = (
        CheckConstraint(
            "evidence_type IN ('event', 'clip', 'search_result', 'snapshot', 'file')",
            name="incident_evidence_type",
        ),
        CheckConstraint(
            "(evidence_type = 'event' AND event_id IS NOT NULL AND clip_id IS NULL "
            "AND search_result_id IS NULL AND event_media_id IS NULL) OR "
            "(evidence_type = 'clip' AND event_id IS NULL AND clip_id IS NOT NULL "
            "AND search_result_id IS NULL AND event_media_id IS NULL) OR "
            "(evidence_type = 'search_result' AND event_id IS NULL AND clip_id IS NULL "
            "AND search_result_id IS NOT NULL AND event_media_id IS NULL) OR "
            "(evidence_type IN ('snapshot', 'file') AND event_id IS NULL AND clip_id IS NULL "
            "AND search_result_id IS NULL AND event_media_id IS NOT NULL)",
            name="incident_evidence_reference_matches_type",
        ),
        Index("ix_incident_evidence_incident_created", "incident_id", "created_at"),
        Index("ix_incident_evidence_organization", "organization_id"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    incident_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("incidents.id", ondelete="CASCADE"), nullable=False
    )
    added_by_user_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    evidence_type: Mapped[str] = mapped_column(String(32), nullable=False)
    event_id: Mapped[uuid.UUID | None] = mapped_column(
        SQLUuid, ForeignKey("events.id", ondelete="SET NULL")
    )
    clip_id: Mapped[uuid.UUID | None] = mapped_column(
        SQLUuid, ForeignKey("clips.id", ondelete="SET NULL")
    )
    search_result_id: Mapped[uuid.UUID | None] = mapped_column(
        SQLUuid, ForeignKey("search_results.id", ondelete="SET NULL")
    )
    event_media_id: Mapped[uuid.UUID | None] = mapped_column(
        SQLUuid, ForeignKey("event_media.id", ondelete="SET NULL")
    )
    title: Mapped[str | None] = mapped_column(String(255))
    note: Mapped[str | None] = mapped_column(Text)

    organization = relationship("Organization")
    incident = relationship("Incident", back_populates="evidence_items")
    added_by_user = relationship("User")
    event = relationship("Event")
    clip = relationship("Clip")
    search_result = relationship("SearchResult")
    event_media = relationship("EventMedia")


class RuntimeTelemetrySample(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "runtime_telemetry_samples"
    __table_args__ = (
        CheckConstraint(
            "inference_fps IS NULL OR inference_fps >= 0",
            name="runtime_telemetry_inference_fps",
        ),
        CheckConstraint(
            "inference_latency_p95_ms IS NULL OR inference_latency_p95_ms >= 0",
            name="runtime_telemetry_latency",
        ),
        CheckConstraint(
            "dropped_frames IS NULL OR dropped_frames >= 0",
            name="runtime_telemetry_dropped_frames",
        ),
        Index(
            "ix_runtime_telemetry_edge_sampled",
            "organization_id",
            "edge_device_id",
            "sampled_at",
        ),
        Index("ix_runtime_telemetry_camera_sampled", "camera_id", "sampled_at"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    edge_device_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("edge_devices.id", ondelete="CASCADE"), nullable=False
    )
    camera_id: Mapped[uuid.UUID | None] = mapped_column(
        SQLUuid, ForeignKey("cameras.id", ondelete="CASCADE")
    )
    sampled_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    provider: Mapped[str] = mapped_column(String(80), nullable=False)
    active_device: Mapped[str | None] = mapped_column(String(120))
    model_name: Mapped[str | None] = mapped_column(String(120))
    model_version: Mapped[str | None] = mapped_column(String(120))
    tracker_name: Mapped[str | None] = mapped_column(String(120))
    fallback_used: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default="0", nullable=False
    )
    inference_fps: Mapped[float | None] = mapped_column(Float)
    inference_latency_p95_ms: Mapped[float | None] = mapped_column(Float)
    frame_age_p95_ms: Mapped[float | None] = mapped_column(Float)
    dropped_frames: Mapped[int | None] = mapped_column(Integer)
    queue_depth: Mapped[int | None] = mapped_column(Integer)
    cpu_percent: Mapped[float | None] = mapped_column(Float)
    memory_mb: Mapped[float | None] = mapped_column(Float)
    gpu_percent: Mapped[float | None] = mapped_column(Float)
    gpu_memory_mb: Mapped[float | None] = mapped_column(Float)
    error_code: Mapped[str | None] = mapped_column(String(100))

    organization = relationship("Organization")
    edge_device = relationship("EdgeDevice")
    camera = relationship("Camera")


class MonitoringAgentDeployment(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "monitoring_agent_deployments"
    __table_args__ = (
        CheckConstraint(
            "status IN ('queued', 'deploying', 'active', 'paused', 'failed', 'revoked')",
            name="monitoring_agent_deployment_status",
        ),
        CheckConstraint(
            "length(config_sha256) = 64",
            name="monitoring_agent_deployment_config_sha256_length",
        ),
        CheckConstraint(
            "failure_code IS NULL OR failure_code IN "
            "('validation_failed', 'edge_offline', 'provider_unavailable', 'deployment_failed')",
            name="monitoring_agent_deployment_failure_code",
        ),
        CheckConstraint(
            "(status = 'failed' AND failure_code IS NOT NULL AND failed_at IS NOT NULL) "
            "OR (status != 'failed' AND failure_code IS NULL AND failed_at IS NULL)",
            name="monitoring_agent_deployment_failure_state",
        ),
        CheckConstraint(
            "status != 'active' OR activated_at IS NOT NULL",
            name="monitoring_agent_deployment_active_timestamp",
        ),
        Index(
            "ix_monitoring_agent_deployments_organization_status",
            "organization_id",
            "status",
        ),
        Index(
            "ix_monitoring_agent_deployments_edge_camera",
            "edge_device_id",
            "camera_id",
        ),
        Index(
            "ix_monitoring_agent_deployments_agent_version",
            "agent_version_id",
            "created_at",
        ),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    site_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("sites.id", ondelete="CASCADE"), nullable=False
    )
    edge_device_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("edge_devices.id", ondelete="CASCADE"), nullable=False
    )
    camera_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("cameras.id", ondelete="CASCADE"), nullable=False
    )
    agent_version_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("monitoring_agent_versions.id", ondelete="CASCADE"), nullable=False
    )
    deployed_by_user_id: Mapped[uuid.UUID] = mapped_column(
        SQLUuid, ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    config_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(
        String(32), default="queued", server_default="queued", nullable=False
    )
    failure_code: Mapped[str | None] = mapped_column(String(100))
    deployment_started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    activated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    failed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    deactivated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    organization = relationship("Organization")
    site = relationship("Site")
    edge_device = relationship("EdgeDevice")
    camera = relationship("Camera")
    agent_version = relationship("MonitoringAgentVersion")
    deployed_by_user = relationship("User")
