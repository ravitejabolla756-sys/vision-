from __future__ import annotations

import uuid

from fastapi import status
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.api.errors import ApiError
from app.api.schemas.model_registry import (
    AssignmentCreateRequest,
    AssignmentResponse,
    EdgeModelAssignment,
)
from app.db.enums import (
    ModelAssignmentScope,
    ModelReleaseStatus,
    ModelRolloutMode,
)
from app.db.mixins import utcnow
from app.db.models import (
    Camera,
    EdgeDevice,
    ModelDeploymentAssignment,
    ModelRegistryEntry,
    Site,
)
from app.services.audit import AuditService
from app.services.model_assignment_devices import bump_assignment_devices
from app.services.model_catalog import ModelCatalogService

_SCOPE_RANK = {
    ModelAssignmentScope.ORGANIZATION: 1,
    ModelAssignmentScope.SITE: 2,
    ModelAssignmentScope.EDGE_DEVICE: 3,
    ModelAssignmentScope.CAMERA: 4,
}


class ModelRegistryService(ModelCatalogService):
    def create_assignment(
        self,
        *,
        organization_id: uuid.UUID,
        user_id: uuid.UUID,
        payload: AssignmentCreateRequest,
        ip_address: str | None,
    ) -> ModelDeploymentAssignment:
        model = self.get_model(organization_id=organization_id, model_id=payload.model_id)
        mode = ModelRolloutMode(payload.rollout_mode)
        self._validate_model_for_mode(model, mode)
        self._validate_assignment_target(organization_id=organization_id, payload=payload)
        previous = self._matching_active_assignment(
            organization_id=organization_id, payload=payload
        )
        now = utcnow()
        if previous is not None:
            previous.is_active = False
            previous.deactivated_at = now
        assignment = ModelDeploymentAssignment(
            organization_id=organization_id,
            model_id=model.id,
            detection_pack=payload.detection_pack,
            scope=ModelAssignmentScope(payload.scope),
            rollout_mode=mode,
            site_id=payload.site_id,
            edge_device_id=payload.edge_device_id,
            camera_id=payload.camera_id,
            assigned_by_user_id=user_id,
            is_active=True,
            supersedes_assignment_id=previous.id if previous else None,
        )
        self.session.add(assignment)
        self.session.flush()
        bump_assignment_devices(self.session, assignment)
        AuditService.record(
            self.session,
            organization_id=organization_id,
            user_id=user_id,
            actor_type="user",
            action="model_assignment_created",
            entity_type="model_deployment_assignment",
            entity_id=assignment.id,
            ip_address=ip_address,
            metadata={
                "model_id": str(model.id),
                "detection_pack": assignment.detection_pack,
                "scope": assignment.scope.value,
                "rollout_mode": assignment.rollout_mode.value,
                "target_id": str(
                    payload.site_id
                    or payload.edge_device_id
                    or payload.camera_id
                    or organization_id
                ),
                "supersedes_assignment_id": str(previous.id) if previous else None,
            },
        )
        self.session.commit()
        return assignment

    def list_assignments(
        self, *, organization_id: uuid.UUID, active_only: bool = False
    ) -> list[ModelDeploymentAssignment]:
        query = (
            select(ModelDeploymentAssignment)
            .options(selectinload(ModelDeploymentAssignment.model))
            .where(ModelDeploymentAssignment.organization_id == organization_id)
        )
        if active_only:
            query = query.where(ModelDeploymentAssignment.is_active.is_(True))
        return list(
            self.session.scalars(query.order_by(ModelDeploymentAssignment.created_at.desc()))
        )

    def rollback_assignment(
        self,
        *,
        organization_id: uuid.UUID,
        user_id: uuid.UUID,
        assignment_id: uuid.UUID,
        ip_address: str | None,
    ) -> ModelDeploymentAssignment:
        current = self._get_assignment(organization_id=organization_id, assignment_id=assignment_id)
        if not current.is_active:
            raise ApiError(
                status_code=status.HTTP_409_CONFLICT,
                code="MODEL_ROLLBACK_UNAVAILABLE",
                message="Only an active assignment can be rolled back.",
            )
        previous: ModelDeploymentAssignment | None = None
        if current.supersedes_assignment_id is not None:
            previous = self._get_assignment(
                organization_id=organization_id, assignment_id=current.supersedes_assignment_id
            )
            self._validate_model_for_mode(previous.model, current.rollout_mode)
        now = utcnow()
        current.is_active = False
        current.deactivated_at = now
        current.rolled_back_at = now
        current.rolled_back_by_user_id = user_id
        result = current
        if previous is not None:
            result = ModelDeploymentAssignment(
                organization_id=organization_id,
                model_id=previous.model_id,
                detection_pack=current.detection_pack,
                scope=current.scope,
                rollout_mode=current.rollout_mode,
                site_id=current.site_id,
                edge_device_id=current.edge_device_id,
                camera_id=current.camera_id,
                assigned_by_user_id=user_id,
                is_active=True,
                supersedes_assignment_id=current.id,
                rollback_of_assignment_id=current.id,
            )
            self.session.add(result)
            self.session.flush()
        bump_assignment_devices(self.session, current)
        AuditService.record(
            self.session,
            organization_id=organization_id,
            user_id=user_id,
            actor_type="user",
            action="model_assignment_rolled_back",
            entity_type="model_deployment_assignment",
            entity_id=result.id,
            ip_address=ip_address,
            metadata={
                "rolled_back_assignment_id": str(current.id),
                "restored_model_id": str(previous.model_id) if previous is not None else None,
                "fallback_revealed": previous is None,
            },
        )
        self.session.commit()
        return result

    def effective_assignments(self, camera: Camera) -> list[ModelDeploymentAssignment]:
        candidates = list(
            self.session.scalars(
                select(ModelDeploymentAssignment)
                .options(selectinload(ModelDeploymentAssignment.model))
                .where(
                    ModelDeploymentAssignment.organization_id == camera.organization_id,
                    ModelDeploymentAssignment.is_active.is_(True),
                )
            )
        )
        eligible = [
            item
            for item in candidates
            if self._matches_camera(item, camera)
            and item.model.release_status is not ModelReleaseStatus.REVOKED
        ]
        selected: dict[tuple[str, str], ModelDeploymentAssignment] = {}
        for item in eligible:
            lane = "shadow" if item.rollout_mode == ModelRolloutMode.SHADOW else "live"
            key = (item.detection_pack, lane)
            current = selected.get(key)
            if current is None or (_SCOPE_RANK[item.scope], item.created_at) > (
                _SCOPE_RANK[current.scope],
                current.created_at,
            ):
                selected[key] = item
        return sorted(
            selected.values(), key=lambda item: (item.detection_pack, item.rollout_mode.value)
        )

    def edge_assignment_response(
        self, assignment: ModelDeploymentAssignment
    ) -> EdgeModelAssignment:
        model = assignment.model
        return EdgeModelAssignment(
            assignment_id=assignment.id,
            detection_pack=assignment.detection_pack,
            rollout_mode=assignment.rollout_mode.value,
            alerts_enabled=assignment.rollout_mode != ModelRolloutMode.SHADOW,
            model_id=model.id,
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
        )

    @staticmethod
    def assignment_response(item: ModelDeploymentAssignment) -> AssignmentResponse:
        return AssignmentResponse(
            id=item.id,
            organization_id=item.organization_id,
            model_id=item.model_id,
            detection_pack=item.detection_pack,
            scope=item.scope.value,
            rollout_mode=item.rollout_mode.value,
            site_id=item.site_id,
            edge_device_id=item.edge_device_id,
            camera_id=item.camera_id,
            assigned_by_user_id=item.assigned_by_user_id,
            is_active=item.is_active,
            alerts_enabled=item.is_active and item.rollout_mode != ModelRolloutMode.SHADOW,
            supersedes_assignment_id=item.supersedes_assignment_id,
            rollback_of_assignment_id=item.rollback_of_assignment_id,
            deactivated_at=item.deactivated_at,
            rolled_back_at=item.rolled_back_at,
            rolled_back_by_user_id=item.rolled_back_by_user_id,
            created_at=item.created_at,
            updated_at=item.updated_at,
        )

    def _get_assignment(
        self, *, organization_id: uuid.UUID, assignment_id: uuid.UUID
    ) -> ModelDeploymentAssignment:
        item = self.session.scalar(
            select(ModelDeploymentAssignment)
            .options(selectinload(ModelDeploymentAssignment.model))
            .where(
                ModelDeploymentAssignment.id == assignment_id,
                ModelDeploymentAssignment.organization_id == organization_id,
            )
        )
        if item is None:
            raise ApiError(
                status_code=status.HTTP_404_NOT_FOUND,
                code="MODEL_ASSIGNMENT_NOT_FOUND",
                message="Model assignment was not found.",
            )
        return item

    def _validate_assignment_target(
        self, *, organization_id: uuid.UUID, payload: AssignmentCreateRequest
    ) -> None:
        target: object | None = None
        if payload.site_id:
            target = self.session.scalar(
                select(Site).where(
                    Site.id == payload.site_id, Site.organization_id == organization_id
                )
            )
        elif payload.edge_device_id:
            target = self.session.scalar(
                select(EdgeDevice).where(
                    EdgeDevice.id == payload.edge_device_id,
                    EdgeDevice.organization_id == organization_id,
                )
            )
        elif payload.camera_id:
            target = self.session.scalar(
                select(Camera).where(
                    Camera.id == payload.camera_id, Camera.organization_id == organization_id
                )
            )
        if payload.scope != "organization" and target is None:
            raise ApiError(
                status_code=status.HTTP_404_NOT_FOUND,
                code="MODEL_ASSIGNMENT_TARGET_NOT_FOUND",
                message="Assignment target was not found.",
            )

    def _matching_active_assignment(
        self, *, organization_id: uuid.UUID, payload: AssignmentCreateRequest
    ) -> ModelDeploymentAssignment | None:
        requested_mode = ModelRolloutMode(payload.rollout_mode)
        lane_modes = (
            {ModelRolloutMode.SHADOW}
            if requested_mode == ModelRolloutMode.SHADOW
            else {ModelRolloutMode.ACTIVE, ModelRolloutMode.CANARY}
        )

        return self.session.scalar(
            select(ModelDeploymentAssignment)
            .where(
                ModelDeploymentAssignment.organization_id == organization_id,
                ModelDeploymentAssignment.detection_pack == payload.detection_pack,
                ModelDeploymentAssignment.scope == ModelAssignmentScope(payload.scope),
                ModelDeploymentAssignment.rollout_mode.in_(lane_modes),
                ModelDeploymentAssignment.site_id == payload.site_id,
                ModelDeploymentAssignment.edge_device_id == payload.edge_device_id,
                ModelDeploymentAssignment.camera_id == payload.camera_id,
                ModelDeploymentAssignment.is_active.is_(True),
            )
            .order_by(ModelDeploymentAssignment.created_at.desc())
        )

    @staticmethod
    def _validate_model_for_mode(model: ModelRegistryEntry, mode: ModelRolloutMode) -> None:
        allowed = {
            ModelRolloutMode.SHADOW: {
                ModelReleaseStatus.SHADOW,
                ModelReleaseStatus.CANARY,
                ModelReleaseStatus.APPROVED,
            },
            ModelRolloutMode.CANARY: {ModelReleaseStatus.CANARY, ModelReleaseStatus.APPROVED},
            ModelRolloutMode.ACTIVE: {ModelReleaseStatus.APPROVED},
        }
        if model.release_status not in allowed[mode]:
            raise ApiError(
                status_code=status.HTTP_409_CONFLICT,
                code="MODEL_RELEASE_NOT_ASSIGNABLE",
                message="Model release state is not assignable for this rollout mode.",
            )

    @staticmethod
    def _matches_camera(assignment: ModelDeploymentAssignment, camera: Camera) -> bool:
        if assignment.scope == ModelAssignmentScope.ORGANIZATION:
            return True
        if assignment.scope == ModelAssignmentScope.SITE:
            return camera.site_id == assignment.site_id
        if assignment.scope == ModelAssignmentScope.EDGE_DEVICE:
            return camera.edge_device_id == assignment.edge_device_id
        return camera.id == assignment.camera_id
