from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    environment: str = Field(default="development", alias="VISIONGUARD_ENV")
    log_level: str = Field(default="INFO", alias="VISIONGUARD_LOG_LEVEL")
    host: str = Field(default="0.0.0.0", alias="BACKEND_HOST")
    port: int = Field(default=8000, alias="BACKEND_PORT")
    api_v1_prefix: str = Field(default="/api/v1", alias="BACKEND_API_V1_PREFIX")
    database_url: str = Field(alias="BACKEND_DATABASE_URL")
    redis_url: str = Field(alias="BACKEND_REDIS_URL")
    object_storage_endpoint: str = Field(alias="BACKEND_OBJECT_STORAGE_ENDPOINT")
    object_storage_public_endpoint: str | None = Field(
        default=None,
        alias="BACKEND_OBJECT_STORAGE_PUBLIC_ENDPOINT",
    )
    object_storage_access_key: str = Field(alias="BACKEND_OBJECT_STORAGE_ACCESS_KEY")
    object_storage_secret_key: str = Field(alias="BACKEND_OBJECT_STORAGE_SECRET_KEY")
    object_storage_bucket: str = Field(alias="BACKEND_OBJECT_STORAGE_BUCKET")
    object_storage_region: str = Field(default="us-east-1", alias="BACKEND_OBJECT_STORAGE_REGION")
    object_storage_secure: bool = Field(default=False, alias="BACKEND_OBJECT_STORAGE_SECURE")
    dev_reset_allowed: bool = Field(default=False, alias="BACKEND_DEV_RESET_ALLOWED")
    seed_owner_email: str = Field(
        default="owner@demo.visionguard.local",
        alias="BACKEND_SEED_OWNER_EMAIL",
    )
    seed_owner_password: str | None = Field(default=None, alias="BACKEND_SEED_OWNER_PASSWORD")
    cors_origins_raw: str = Field(default="http://localhost:3000", alias="BACKEND_CORS_ORIGINS")
    auth_secret_key: str = Field(alias="BACKEND_AUTH_SECRET_KEY")
    access_token_ttl_minutes: int = Field(default=15, alias="BACKEND_ACCESS_TOKEN_TTL_MINUTES")
    refresh_token_ttl_days: int = Field(default=7, alias="BACKEND_REFRESH_TOKEN_TTL_DAYS")
    access_cookie_name: str = Field(
        default="visionguard_access", alias="BACKEND_ACCESS_COOKIE_NAME"
    )
    refresh_cookie_name: str = Field(
        default="visionguard_refresh", alias="BACKEND_REFRESH_COOKIE_NAME"
    )
    csrf_cookie_name: str = Field(default="visionguard_csrf", alias="BACKEND_CSRF_COOKIE_NAME")
    csrf_header_name: str = Field(default="X-CSRF-Token", alias="BACKEND_CSRF_HEADER_NAME")
    auth_cookie_secure: bool = Field(default=False, alias="BACKEND_AUTH_COOKIE_SECURE")
    auth_cookie_samesite: Literal["lax", "strict", "none"] = Field(
        default="lax",
        alias="BACKEND_AUTH_COOKIE_SAMESITE",
    )
    auth_cookie_domain: str | None = Field(default=None, alias="BACKEND_AUTH_COOKIE_DOMAIN")
    auth_cookie_path: str = Field(default="/", alias="BACKEND_AUTH_COOKIE_PATH")
    gemini_api_key: str | None = Field(default=None, alias="BACKEND_GEMINI_API_KEY")
    # Copilot — disabled by default so the platform starts even when Ollama is absent
    copilot_enabled: bool = Field(default=False, alias="BACKEND_COPILOT_ENABLED")
    ollama_url: str = Field(default="http://127.0.0.1:11434", alias="BACKEND_OLLAMA_URL")
    ollama_model: str = Field(default="qwen3:4b", alias="BACKEND_OLLAMA_MODEL")
    ollama_timeout_seconds: float = Field(default=10.0, alias="BACKEND_OLLAMA_TIMEOUT_SECONDS")
    invitation_ttl_hours: int = Field(
        default=72,
        ge=1,
        le=720,
        alias="BACKEND_INVITATION_TTL_HOURS",
    )
    edge_pairing_code_ttl_minutes: int = Field(
        default=15,
        ge=5,
        le=120,
        alias="BACKEND_EDGE_PAIRING_CODE_TTL_MINUTES",
    )
    edge_heartbeat_interval_seconds: int = Field(
        default=30,
        ge=10,
        le=300,
        alias="BACKEND_EDGE_HEARTBEAT_INTERVAL_SECONDS",
    )
    edge_offline_threshold_seconds: int = Field(
        default=120,
        ge=30,
        le=3600,
        alias="BACKEND_EDGE_OFFLINE_THRESHOLD_SECONDS",
    )
    camera_health_expected_interval_seconds: int = Field(
        default=30,
        ge=5,
        le=3600,
        alias="BACKEND_CAMERA_HEALTH_EXPECTED_INTERVAL_SECONDS",
    )
    camera_offline_threshold_seconds: int = Field(
        default=120,
        ge=30,
        le=86400,
        alias="BACKEND_CAMERA_OFFLINE_THRESHOLD_SECONDS",
    )
    camera_health_max_batch_size: int = Field(
        default=50,
        ge=1,
        le=200,
        alias="BACKEND_CAMERA_HEALTH_MAX_BATCH_SIZE",
    )
    camera_health_history_limit: int = Field(
        default=100,
        ge=1,
        le=500,
        alias="BACKEND_CAMERA_HEALTH_HISTORY_LIMIT",
    )
    event_snapshot_max_bytes: int = Field(
        default=5 * 1024 * 1024,
        ge=1,
        le=25 * 1024 * 1024,
        alias="BACKEND_EVENT_SNAPSHOT_MAX_BYTES",
    )
    event_clip_max_bytes: int = Field(
        default=50 * 1024 * 1024,
        ge=1,
        le=500 * 1024 * 1024,
        alias="BACKEND_EVENT_CLIP_MAX_BYTES",
    )
    event_max_media_items: int = Field(
        default=4,
        ge=1,
        le=20,
        alias="BACKEND_EVENT_MAX_MEDIA_ITEMS",
    )
    media_upload_url_ttl_seconds: int = Field(
        default=300,
        ge=60,
        le=3600,
        alias="BACKEND_MEDIA_UPLOAD_URL_TTL_SECONDS",
    )
    media_download_url_ttl_seconds: int = Field(
        default=300,
        ge=60,
        le=3600,
        alias="BACKEND_MEDIA_DOWNLOAD_URL_TTL_SECONDS",
    )
    snapshot_retention_days: int = Field(
        default=60, ge=1, le=3650, alias="BACKEND_SNAPSHOT_RETENTION_DAYS"
    )
    clip_retention_days: int = Field(default=30, ge=1, le=3650, alias="BACKEND_CLIP_RETENTION_DAYS")
    frontend_app_url: str = Field(default="http://localhost:3000", alias="NEXT_PUBLIC_APP_URL")
    realtime_enabled: bool = Field(default=True, alias="BACKEND_REALTIME_ENABLED")
    realtime_redis_channel_namespace: str = Field(
        default="visionguard:events",
        min_length=1,
        max_length=100,
        alias="BACKEND_REALTIME_REDIS_CHANNEL_NAMESPACE",
    )
    realtime_heartbeat_interval_seconds: int = Field(
        default=15,
        ge=5,
        le=300,
        alias="BACKEND_REALTIME_HEARTBEAT_INTERVAL_SECONDS",
    )
    realtime_auth_revalidation_interval_seconds: int = Field(
        default=30,
        ge=1,
        le=300,
        alias="BACKEND_REALTIME_AUTH_REVALIDATION_INTERVAL_SECONDS",
    )
    realtime_max_connections_per_user: int = Field(
        default=5,
        ge=1,
        le=20,
        alias="BACKEND_REALTIME_MAX_CONNECTIONS_PER_USER",
    )
    realtime_connection_queue_size: int = Field(
        default=20,
        ge=1,
        le=200,
        alias="BACKEND_REALTIME_CONNECTION_QUEUE_SIZE",
    )
    websocket_origins_raw: str | None = Field(
        default=None,
        alias="BACKEND_WEBSOCKET_ORIGINS",
    )
    notifications_enabled: bool = Field(default=True, alias="NOTIFICATIONS_ENABLED")
    email_provider: Literal["console", "resend"] = Field(default="console", alias="EMAIL_PROVIDER")
    public_app_url: str = Field(default="http://localhost:3000", alias="PUBLIC_APP_URL")
    email_from_address: str | None = Field(default=None, alias="EMAIL_FROM_ADDRESS")
    email_from_name: str = Field(default="VisionGuard AI", alias="EMAIL_FROM_NAME")
    resend_api_key: str | None = Field(default=None, alias="RESEND_API_KEY")
    resend_webhook_secret: str | None = Field(default=None, alias="RESEND_WEBHOOK_SECRET")
    notification_worker_poll_seconds: int = Field(
        default=2,
        ge=1,
        le=60,
        alias="NOTIFICATION_WORKER_POLL_SECONDS",
    )
    notification_max_attempts: int = Field(
        default=5,
        ge=1,
        le=20,
        alias="NOTIFICATION_MAX_ATTEMPTS",
    )
    notification_retry_base_seconds: int = Field(
        default=30,
        ge=1,
        le=3600,
        alias="NOTIFICATION_RETRY_BASE_SECONDS",
    )
    notification_worker_lease_seconds: int = Field(
        default=120,
        ge=10,
        le=3600,
        alias="NOTIFICATION_WORKER_LEASE_SECONDS",
    )
    notification_worker_batch_size: int = Field(
        default=10,
        ge=1,
        le=100,
        alias="NOTIFICATION_WORKER_BATCH_SIZE",
    )
    metrics_max_batch_size: int = Field(default=500, ge=1, le=500, alias="METRICS_MAX_BATCH_SIZE")
    metrics_allowed_bucket_seconds_raw: str = Field(
        default="60,300,900,3600",
        alias="METRICS_ALLOWED_BUCKET_SECONDS",
    )
    metrics_max_future_skew_seconds: int = Field(
        default=120,
        ge=0,
        le=3600,
        alias="METRICS_MAX_FUTURE_SKEW_SECONDS",
    )
    metrics_max_ingestion_age_days: int = Field(
        default=90,
        ge=1,
        le=3650,
        alias="METRICS_MAX_INGESTION_AGE_DAYS",
    )
    metrics_raw_retention_days: int = Field(
        default=90,
        ge=1,
        le=3650,
        alias="METRICS_RAW_RETENTION_DAYS",
    )
    metrics_daily_retention_days: int = Field(
        default=730,
        ge=1,
        le=3650,
        alias="METRICS_DAILY_RETENTION_DAYS",
    )
    metrics_current_stale_seconds: int = Field(
        default=180,
        ge=30,
        le=86400,
        alias="METRICS_CURRENT_STALE_SECONDS",
    )
    metrics_max_query_days: int = Field(
        default=31,
        ge=1,
        le=366,
        alias="METRICS_MAX_QUERY_DAYS",
    )
    metrics_max_timeseries_points: int = Field(
        default=500,
        ge=1,
        le=5000,
        alias="METRICS_MAX_TIMESERIES_POINTS",
    )
    metrics_worker_poll_seconds: int = Field(
        default=60,
        ge=1,
        le=3600,
        alias="METRICS_WORKER_POLL_SECONDS",
    )
    approved_demo_asset_ids_raw: str = Field(default="", alias="BACKEND_APPROVED_DEMO_ASSET_IDS")
    founder_metrics_enabled: bool = Field(default=False, alias="BACKEND_FOUNDER_METRICS_ENABLED")
    founder_metrics_emails_raw: str = Field(default="", alias="BACKEND_FOUNDER_METRICS_EMAILS")

    @property
    def cors_origins(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins_raw.split(",") if origin.strip()]

    @property
    def websocket_origins(self) -> list[str]:
        raw = self.websocket_origins_raw if self.websocket_origins_raw is not None else ""
        explicit = [origin.strip() for origin in raw.split(",") if origin.strip()]
        origins = explicit or self.cors_origins
        if self.frontend_app_url and self.frontend_app_url not in origins:
            origins.append(self.frontend_app_url)
        return origins

    @property
    def metrics_allowed_bucket_seconds(self) -> set[int]:
        values: set[int] = set()
        for raw in self.metrics_allowed_bucket_seconds_raw.split(","):
            raw = raw.strip()
            if not raw:
                continue
            try:
                value = int(raw)
            except ValueError:
                continue
            if 1 <= value <= 86400:
                values.add(value)
        return values or {60}

    @property
    def approved_demo_asset_ids(self) -> frozenset[str]:
        return frozenset(
            item.strip() for item in self.approved_demo_asset_ids_raw.split(",") if item.strip()
        )

    @property
    def founder_metrics_emails(self) -> frozenset[str]:
        return frozenset(
            item.strip().lower()
            for item in self.founder_metrics_emails_raw.split(",")
            if item.strip()
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()


def reset_settings_cache() -> None:
    get_settings.cache_clear()
