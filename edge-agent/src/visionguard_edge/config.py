from __future__ import annotations

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class EdgeSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    environment: str = Field(default="development", alias="EDGE_AGENT_ENV")
    log_level: str = Field(default="INFO", alias="EDGE_AGENT_LOG_LEVEL")
    device_id: str = Field(alias="EDGE_AGENT_DEVICE_ID")
    cloud_api_url: str = Field(alias="EDGE_AGENT_CLOUD_API_URL")


@lru_cache
def get_settings() -> EdgeSettings:
    return EdgeSettings()  # type: ignore[call-arg]
