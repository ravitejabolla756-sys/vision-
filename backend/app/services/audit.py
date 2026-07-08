from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy.orm import Session

from app.core.request_context import get_request_id
from app.db.models import AuditLog


class AuditService:
    @staticmethod
    def record(
        session: Session,
        *,
        organization_id: uuid.UUID,
        action: str,
        entity_type: str,
        actor_type: str,
        user_id: uuid.UUID | None = None,
        entity_id: uuid.UUID | None = None,
        ip_address: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        session.add(
            AuditLog(
                organization_id=organization_id,
                user_id=user_id,
                actor_type=actor_type,
                action=action,
                entity_type=entity_type,
                entity_id=entity_id,
                request_id=get_request_id(),
                ip_address=ip_address,
                audit_metadata=metadata or None,
            )
        )
