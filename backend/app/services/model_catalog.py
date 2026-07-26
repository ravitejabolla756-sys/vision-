from __future__ import annotations

import uuid

from fastapi import status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.api.errors import ApiError
from app.api.schemas.model_registry import (
    ModelCreateRequest,
    ModelResponse,
    ReleaseTransitionRequest,
    ReleaseTransitionResponse,
    SiteCreateRequest,
    SiteResponse,
)
from app.db.enums import ModelReleaseStatus
from app.db.mixins import utcnow
from app.db.models import ModelRegistryEntry, ModelReleaseTransition, Site
from app.services.audit import AuditService
from app.services.model_assignment_devices import deactivate_model_assignments

_ALLOWED_TRANSITIONS: dict[ModelReleaseStatus, set[ModelReleaseStatus]] = {
    ModelReleaseStatus.DRAFT: {ModelReleaseStatus.EVALUATED, ModelReleaseStatus.REVOKED},
    ModelReleaseStatus.EVALUATED: {ModelReleaseStatus.SHADOW, ModelReleaseStatus.REVOKED},
    ModelReleaseStatus.SHADOW: {ModelReleaseStatus.CANARY, ModelReleaseStatus.REVOKED},
    ModelReleaseStatus.CANARY: {ModelReleaseStatus.APPROVED, ModelReleaseStatus.REVOKED},
    ModelReleaseStatus.APPROVED: {ModelReleaseStatus.DEPRECATED, ModelReleaseStatus.REVOKED},
    ModelReleaseStatus.DEPRECATED: {ModelReleaseStatus.REVOKED},
    ModelReleaseStatus.REVOKED: set(),
}


class ModelCatalogService:
    def __init__(self, *, session: Session) -> None:
        self.session = session

    def create_site(
        self,
        *,
        organization_id: uuid.UUID,
        user_id: uuid.UUID,
        payload: SiteCreateRequest,
        ip_address: str | None,
    ) -> Site:
        site = Site(organization_id=organization_id, name=payload.name, created_by_user_id=user_id)
        self.session.add(site)
        AuditService.record(
            self.session,
            organization_id=organization_id,
            user_id=user_id,
            actor_type="user",
            action="model_site_created",
            entity_type="site",
            entity_id=site.id,
            ip_address=ip_address,
        )
        self._commit_conflict("SITE_NAME_CONFLICT", "A site with this name already exists.")
        return site

    def list_sites(self, *, organization_id: uuid.UUID) -> list[Site]:
        return list(
            self.session.scalars(
                select(Site)
                .where(Site.organization_id == organization_id)
                .order_by(Site.name.asc())
            )
        )

    def create_model(
        self,
        *,
        organization_id: uuid.UUID,
        user_id: uuid.UUID,
        payload: ModelCreateRequest,
        ip_address: str | None,
    ) -> ModelRegistryEntry:
        model = ModelRegistryEntry(
            organization_id=organization_id,
            model_name=payload.model_name,
            model_type=payload.model_type,
            version=payload.version,
            sha256=payload.sha256,
            runtime=payload.runtime,
            input_shape=list(payload.input_shape),
            output_contract=payload.output_contract,
            supported_classes=payload.supported_classes,
            license_name=payload.license,
            dataset_version=payload.dataset_version,
            evaluation_report_version=payload.evaluation_report_version,
            target_hardware=payload.target_hardware,
            release_status=ModelReleaseStatus.DRAFT,
            created_by_user_id=user_id,
        )
        self.session.add(model)
        AuditService.record(
            self.session,
            organization_id=organization_id,
            user_id=user_id,
            actor_type="user",
            action="model_registered",
            entity_type="model_registry_entry",
            entity_id=model.id,
            ip_address=ip_address,
            metadata={
                "model_name": model.model_name,
                "version": model.version,
                "sha256": model.sha256,
                "license": model.license_name,
            },
        )
        self._commit_conflict(
            "MODEL_VERSION_CONFLICT", "This model version or checksum is already registered."
        )
        return model

    def list_models(self, *, organization_id: uuid.UUID) -> list[ModelRegistryEntry]:
        return list(
            self.session.scalars(
                select(ModelRegistryEntry)
                .where(ModelRegistryEntry.organization_id == organization_id)
                .order_by(ModelRegistryEntry.created_at.desc())
            )
        )

    def get_model(self, *, organization_id: uuid.UUID, model_id: uuid.UUID) -> ModelRegistryEntry:
        model = self.session.scalar(
            select(ModelRegistryEntry)
            .options(selectinload(ModelRegistryEntry.transitions))
            .where(
                ModelRegistryEntry.id == model_id,
                ModelRegistryEntry.organization_id == organization_id,
            )
        )
        if model is None:
            raise ApiError(
                status_code=status.HTTP_404_NOT_FOUND,
                code="MODEL_NOT_FOUND",
                message="Model was not found.",
            )
        return model

    def transition_model(
        self,
        *,
        organization_id: uuid.UUID,
        user_id: uuid.UUID,
        model_id: uuid.UUID,
        payload: ReleaseTransitionRequest,
        ip_address: str | None,
    ) -> ModelReleaseTransition:
        model = self.get_model(organization_id=organization_id, model_id=model_id)
        target = ModelReleaseStatus(payload.target_status)
        if target not in _ALLOWED_TRANSITIONS[model.release_status]:
            raise ApiError(
                status_code=status.HTTP_409_CONFLICT,
                code="MODEL_RELEASE_TRANSITION_INVALID",
                message="Model release state transition is invalid.",
            )
        if target == ModelReleaseStatus.EVALUATED:
            report_version = payload.evaluation_report_version or model.evaluation_report_version
            if not report_version or not payload.evaluation_evidence:
                raise ApiError(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    code="MODEL_EVALUATION_EVIDENCE_REQUIRED",
                    message="Evaluation report version and safe evidence are required.",
                )
            model.evaluation_report_version = report_version
        if (
            target
            in {ModelReleaseStatus.SHADOW, ModelReleaseStatus.CANARY, ModelReleaseStatus.APPROVED}
            and not model.evaluation_report_version
        ):
            raise ApiError(
                status_code=status.HTTP_409_CONFLICT,
                code="MODEL_NOT_EVALUATED",
                message="An evaluated report version is required before rollout.",
            )
        previous = model.release_status
        model.release_status = target
        if target == ModelReleaseStatus.APPROVED:
            model.approved_by_user_id = user_id
            model.approved_at = utcnow()
        transition = ModelReleaseTransition(
            organization_id=organization_id,
            model_id=model.id,
            from_status=previous,
            to_status=target,
            changed_by_user_id=user_id,
            evaluation_evidence=payload.evaluation_evidence,
        )
        self.session.add(transition)
        if target == ModelReleaseStatus.REVOKED:
            deactivate_model_assignments(self.session, model=model)
        AuditService.record(
            self.session,
            organization_id=organization_id,
            user_id=user_id,
            actor_type="user",
            action="model_release_status_changed",
            entity_type="model_registry_entry",
            entity_id=model.id,
            ip_address=ip_address,
            metadata={
                "from": previous.value,
                "to": target.value,
                "evaluation_report_version": model.evaluation_report_version,
            },
        )
        self.session.commit()
        return transition

    @staticmethod
    def model_response(model: ModelRegistryEntry) -> ModelResponse:
        return ModelResponse(
            id=model.id,
            organization_id=model.organization_id,
            model_name=model.model_name,
            model_type=model.model_type,
            version=model.version,
            sha256=model.sha256,
            runtime=model.runtime,
            input_shape=model.input_shape,
            output_contract=model.output_contract,
            supported_classes=model.supported_classes,
            license=model.license_name,
            dataset_version=model.dataset_version,
            evaluation_report_version=model.evaluation_report_version,
            target_hardware=model.target_hardware,
            release_status=model.release_status.value,
            created_by_user_id=model.created_by_user_id,
            approved_by_user_id=model.approved_by_user_id,
            approved_at=model.approved_at,
            created_at=model.created_at,
            updated_at=model.updated_at,
        )

    @staticmethod
    def site_response(site: Site) -> SiteResponse:
        return SiteResponse.model_validate(site)

    @staticmethod
    def transition_response(item: ModelReleaseTransition) -> ReleaseTransitionResponse:
        return ReleaseTransitionResponse(
            id=item.id,
            model_id=item.model_id,
            from_status=item.from_status.value,
            to_status=item.to_status.value,
            changed_by_user_id=item.changed_by_user_id,
            evaluation_evidence=item.evaluation_evidence,
            created_at=item.created_at,
        )

    def _commit_conflict(self, code: str, message: str) -> None:
        try:
            self.session.commit()
        except IntegrityError as exc:
            self.session.rollback()
            raise ApiError(
                status_code=status.HTTP_409_CONFLICT, code=code, message=message
            ) from exc
