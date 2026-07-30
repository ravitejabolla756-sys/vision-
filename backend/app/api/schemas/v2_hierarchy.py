from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import ConfigDict, Field, model_validator

from app.api.schemas.common import StrictRequestModel


class BuildingCreateRequest(StrictRequestModel):
    model_config = ConfigDict(
        json_schema_extra={"examples": [{"name": "Main Block", "code": "MAIN"}]}
    )

    name: str = Field(min_length=1, max_length=255)
    code: str | None = Field(default=None, min_length=1, max_length=80)
    enabled: bool = True


class BuildingResponse(StrictRequestModel):
    model_config = ConfigDict(from_attributes=True, extra="forbid")

    id: uuid.UUID
    organization_id: uuid.UUID
    site_id: uuid.UUID
    name: str
    code: str | None
    enabled: bool
    created_by_user_id: uuid.UUID | None
    created_at: datetime
    updated_at: datetime
    deleted_at: datetime | None


class FloorCreateRequest(StrictRequestModel):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [{"name": "Ground Floor", "level_label": "G", "sort_order": 0}]
        }
    )

    name: str = Field(min_length=1, max_length=255)
    level_label: str | None = Field(default=None, min_length=1, max_length=80)
    sort_order: int = Field(default=0, ge=-1000, le=1000)
    enabled: bool = True


class FloorResponse(StrictRequestModel):
    model_config = ConfigDict(from_attributes=True, extra="forbid")

    id: uuid.UUID
    organization_id: uuid.UUID
    site_id: uuid.UUID
    building_id: uuid.UUID
    name: str
    level_label: str | None
    sort_order: int
    enabled: bool
    created_by_user_id: uuid.UUID | None
    created_at: datetime
    updated_at: datetime
    deleted_at: datetime | None


class AreaCreateRequest(StrictRequestModel):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "building_id": "7b3f97dd-f5f0-43aa-9730-5a9c06303729",
                    "floor_id": "681d1a29-cd3d-44e8-912e-3f354958e349",
                    "name": "North Corridor",
                    "area_type": "corridor",
                }
            ]
        }
    )

    building_id: uuid.UUID | None = None
    floor_id: uuid.UUID | None = None
    parent_area_id: uuid.UUID | None = None
    name: str = Field(min_length=1, max_length=255)
    area_type: str = Field(default="general", min_length=1, max_length=80)
    enabled: bool = True

    @model_validator(mode="after")
    def floor_requires_building(self) -> AreaCreateRequest:
        if self.floor_id is not None and self.building_id is None:
            raise ValueError("building_id is required when floor_id is provided")
        return self


class AreaResponse(StrictRequestModel):
    model_config = ConfigDict(from_attributes=True, extra="forbid")

    id: uuid.UUID
    organization_id: uuid.UUID
    site_id: uuid.UUID
    building_id: uuid.UUID | None
    floor_id: uuid.UUID | None
    parent_area_id: uuid.UUID | None
    name: str
    area_type: str
    enabled: bool
    created_by_user_id: uuid.UUID | None
    created_at: datetime
    updated_at: datetime
    deleted_at: datetime | None
