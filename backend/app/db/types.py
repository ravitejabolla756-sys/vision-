from __future__ import annotations

from sqlalchemy import JSON, String
from sqlalchemy.dialects.postgresql import JSONB

JSON_VARIANT = JSON().with_variant(JSONB(astext_type=String()), "postgresql")
