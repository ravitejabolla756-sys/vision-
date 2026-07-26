from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.mixins import utcnow
from app.db.models import Camera, EdgeDevice, ModelDeploymentAssignment, ModelRegistryEntry


def bump_assignment_devices(session: Session, assignment: ModelDeploymentAssignment) -> None:
    query = select(EdgeDevice).where(EdgeDevice.organization_id == assignment.organization_id)
    if assignment.edge_device_id:
        query = query.where(EdgeDevice.id == assignment.edge_device_id)
    elif assignment.camera_id:
        query = query.join(Camera, Camera.edge_device_id == EdgeDevice.id).where(
            Camera.id == assignment.camera_id
        )
    elif assignment.site_id:
        query = query.join(Camera, Camera.edge_device_id == EdgeDevice.id).where(
            Camera.site_id == assignment.site_id
        )
    for device in set(session.scalars(query)):
        device.config_revision += 1


def deactivate_model_assignments(session: Session, *, model: ModelRegistryEntry) -> None:
    for assignment in session.scalars(
        select(ModelDeploymentAssignment).where(
            ModelDeploymentAssignment.model_id == model.id,
            ModelDeploymentAssignment.is_active.is_(True),
        )
    ):
        assignment.is_active = False
        assignment.deactivated_at = utcnow()
        bump_assignment_devices(session, assignment)
