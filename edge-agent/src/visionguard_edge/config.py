from __future__ import annotations

from functools import lru_cache
from pathlib import Path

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
    cloud_api_url: str = Field(
        default="http://localhost:8000/api/v1",
        alias="EDGE_AGENT_CLOUD_API_URL",
    )
    identity_path: Path | None = Field(default=None, alias="EDGE_AGENT_IDENTITY_PATH")
    config_cache_path: Path | None = Field(default=None, alias="EDGE_AGENT_CONFIG_CACHE_PATH")
    outbox_path: Path | None = Field(default=None, alias="EDGE_AGENT_OUTBOX_PATH")
    metrics_outbox_path: Path | None = Field(
        default=None,
        alias="EDGE_AGENT_METRICS_OUTBOX_PATH",
    )
    credential_store_path: Path | None = Field(
        default=None,
        alias="EDGE_AGENT_CREDENTIAL_STORE_PATH",
    )
    credential_master_key_file: Path | None = Field(
        default=None,
        alias="EDGE_AGENT_CREDENTIAL_MASTER_KEY_FILE",
    )
    credential_master_key_b64: str | None = Field(
        default=None,
        alias="EDGE_AGENT_CREDENTIAL_MASTER_KEY_B64",
    )
    ffmpeg_path: str = Field(default="ffmpeg", alias="EDGE_AGENT_FFMPEG_PATH")
    ffprobe_path: str = Field(default="ffprobe", alias="EDGE_AGENT_FFPROBE_PATH")
    rtsp_transport: str = Field(default="tcp", alias="EDGE_AGENT_RTSP_TRANSPORT")
    rtsp_probe_timeout_seconds: float = Field(
        default=8.0,
        gt=0,
        le=120,
        alias="EDGE_AGENT_RTSP_PROBE_TIMEOUT_SECONDS",
    )
    rtsp_read_timeout_seconds: float = Field(
        default=15.0,
        gt=0,
        le=300,
        alias="EDGE_AGENT_RTSP_READ_TIMEOUT_SECONDS",
    )
    rtsp_sample_fps: float = Field(
        default=2.0,
        gt=0,
        le=30,
        alias="EDGE_AGENT_RTSP_SAMPLE_FPS",
    )
    rtsp_max_concurrent_streams: int = Field(
        default=8,
        ge=1,
        le=128,
        alias="EDGE_AGENT_RTSP_MAX_CONCURRENT_STREAMS",
    )
    rtsp_backoff_base_seconds: float = Field(
        default=1.0,
        gt=0,
        le=60,
        alias="EDGE_AGENT_RTSP_BACKOFF_BASE_SECONDS",
    )
    rtsp_backoff_max_seconds: float = Field(
        default=60.0,
        gt=0,
        le=600,
        alias="EDGE_AGENT_RTSP_BACKOFF_MAX_SECONDS",
    )
    request_timeout_seconds: float = Field(
        default=10.0,
        gt=0,
        le=120,
        alias="EDGE_AGENT_REQUEST_TIMEOUT_SECONDS",
    )
    retry_max_attempts: int = Field(
        default=5,
        ge=1,
        le=20,
        alias="EDGE_AGENT_RETRY_MAX_ATTEMPTS",
    )
    retry_base_delay_seconds: float = Field(
        default=1.0,
        gt=0,
        le=60,
        alias="EDGE_AGENT_RETRY_BASE_DELAY_SECONDS",
    )
    retry_max_delay_seconds: float = Field(
        default=30.0,
        gt=0,
        le=300,
        alias="EDGE_AGENT_RETRY_MAX_DELAY_SECONDS",
    )


@lru_cache
def get_settings() -> EdgeSettings:
    return EdgeSettings()
