from __future__ import annotations

from enum import Enum

from sqlalchemy import JSON, String
from sqlalchemy.dialects.postgresql import JSONB

JSON_VARIANT = JSON().with_variant(JSONB(astext_type=String()), "postgresql")


def enum_values[EnumType: Enum](enum_class: type[EnumType]) -> list[str]:
    return [str(member.value) for member in enum_class]
