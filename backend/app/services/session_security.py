from __future__ import annotations

from sqlalchemy import update
from sqlalchemy.orm import Session

from app.db.mixins import utcnow
from app.db.models import RefreshToken, User


def revoke_user_sessions(session: Session, user: User) -> None:
    revoked_at = utcnow()
    user.session_version += 1
    session.execute(
        update(RefreshToken)
        .where(
            RefreshToken.user_id == user.id,
            RefreshToken.revoked_at.is_(None),
        )
        .values(revoked_at=revoked_at)
    )
