from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, model_validator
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
    local_control_enabled: bool = Field(default=False, alias="EDGE_AGENT_LOCAL_CONTROL_ENABLED")
    local_control_host: str = Field(default="127.0.0.1", alias="EDGE_AGENT_LOCAL_CONTROL_HOST")
    local_control_port: int = Field(
        default=8765, ge=1, le=65535, alias="EDGE_AGENT_LOCAL_CONTROL_PORT"
    )
    local_control_token: SecretStr | None = Field(
        default=None, alias="EDGE_AGENT_LOCAL_CONTROL_TOKEN"
    )
    local_control_allowed_origins: str = Field(
        default="http://localhost:3000", alias="EDGE_AGENT_LOCAL_CONTROL_ALLOWED_ORIGINS"
    )
    local_control_tls_cert_file: Path | None = Field(
        default=None, alias="EDGE_AGENT_LOCAL_CONTROL_TLS_CERT_FILE"
    )
    local_control_tls_key_file: Path | None = Field(
        default=None, alias="EDGE_AGENT_LOCAL_CONTROL_TLS_KEY_FILE"
    )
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
    recording_enabled: bool = Field(default=True, alias="EDGE_AGENT_RECORDING_ENABLED")
    recording_root: Path | None = Field(default=None, alias="EDGE_AGENT_RECORDING_ROOT")
    recording_catalogue_path: Path | None = Field(
        default=None, alias="EDGE_AGENT_RECORDING_CATALOGUE_PATH"
    )
    recording_storage_reserve_bytes: int = Field(
        default=5 * 1024 * 1024 * 1024,
        ge=0,
        alias="EDGE_AGENT_RECORDING_STORAGE_RESERVE_BYTES",
    )
    recording_max_concurrent_cameras: int = Field(
        default=4, ge=1, le=128, alias="EDGE_AGENT_RECORDING_MAX_CONCURRENT_CAMERAS"
    )
    recording_retry_base_seconds: float = Field(
        default=1.0, gt=0, le=60, alias="EDGE_AGENT_RECORDING_RETRY_BASE_SECONDS"
    )
    recording_retry_max_seconds: float = Field(
        default=60.0, gt=0, le=600, alias="EDGE_AGENT_RECORDING_RETRY_MAX_SECONDS"
    )
    recording_retention_batch_size: int = Field(
        default=100, ge=1, le=1000, alias="EDGE_AGENT_RECORDING_RETENTION_BATCH_SIZE"
    )
    recording_sync_batch_size: int = Field(
        default=100, ge=1, le=500, alias="EDGE_AGENT_RECORDING_SYNC_BATCH_SIZE"
    )

    recording_media_worker_enabled: bool = Field(
        default=True,
        alias="EDGE_AGENT_RECORDING_MEDIA_WORKER_ENABLED",
    )
    recording_media_work_root: Path | None = Field(
        default=None,
        alias="EDGE_AGENT_RECORDING_MEDIA_WORK_ROOT",
    )
    recording_media_job_poll_interval_seconds: float = Field(
        default=5.0,
        gt=0,
        le=300,
        alias="EDGE_AGENT_RECORDING_MEDIA_JOB_POLL_INTERVAL_SECONDS",
    )
    recording_media_job_batch_size: int = Field(
        default=5,
        ge=1,
        le=50,
        alias="EDGE_AGENT_RECORDING_MEDIA_JOB_BATCH_SIZE",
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

    # ---------------------------------------------------------------------------
    # Phase 10A AI Inference Foundation Settings
    # ---------------------------------------------------------------------------
    ai_enabled: bool = Field(default=False, alias="EDGE_AGENT_AI_ENABLED")
    ai_runtime: str = Field(default="onnx", alias="EDGE_AGENT_AI_RUNTIME")
    ai_device: str = Field(default="cpu", alias="EDGE_AGENT_AI_DEVICE")
    detector_provider: Literal[
        "existing_onnx",
        "onnx_cpu",
        "openvino",
        "nvidia_deepstream",
    ] = Field(default="existing_onnx", alias="EDGE_DETECTOR_PROVIDER")
    detector_strict: bool = Field(default=False, alias="EDGE_DETECTOR_STRICT")
    openvino_device: Literal["GPU", "CPU", "AUTO"] = Field(
        default="GPU",
        alias="EDGE_OPENVINO_DEVICE",
    )
    openvino_model_path: Path | None = Field(
        default=None,
        alias="EDGE_OPENVINO_MODEL_PATH",
    )
    openvino_model_precision: Literal["FP32", "FP16"] = Field(
        default="FP16",
        alias="EDGE_OPENVINO_MODEL_PRECISION",
    )
    detection_profile: Literal[
        "standard",
        "traffic",
        "distant_people",
        "indoor",
        "custom",
    ] = Field(default="standard", alias="EDGE_DETECTION_PROFILE")
    ai_model_path: Path | None = Field(default=None, alias="EDGE_AGENT_AI_MODEL_PATH")
    ai_model_name: str | None = Field(default=None, alias="EDGE_AGENT_AI_MODEL_NAME")
    ai_confidence_threshold: float = Field(
        default=0.45,
        ge=0.0,
        le=1.0,
        alias="EDGE_AGENT_AI_CONFIDENCE_THRESHOLD",
    )
    ai_candidate_confidence_floor: float = Field(
        default=0.05,
        ge=0.01,
        le=1.0,
        alias="EDGE_AGENT_AI_CANDIDATE_CONFIDENCE_FLOOR",
    )
    ai_nms_threshold: float = Field(
        default=0.45,
        ge=0.0,
        le=1.0,
        alias="EDGE_AGENT_AI_NMS_THRESHOLD",
    )
    ai_input_width: int = Field(
        default=640,
        ge=32,
        le=1280,
        alias="EDGE_AGENT_AI_INPUT_WIDTH",
    )
    ai_input_height: int = Field(
        default=640,
        ge=32,
        le=1280,
        alias="EDGE_AGENT_AI_INPUT_HEIGHT",
    )
    ai_inference_fps: float = Field(
        default=2.0,
        gt=0.0,
        le=30.0,
        alias="EDGE_AGENT_AI_INFERENCE_FPS",
    )
    ai_max_frame_age_ms: float = Field(
        default=2000.0,
        gt=0.0,
        alias="EDGE_AGENT_AI_MAX_FRAME_AGE_MS",
    )
    ai_model_sha256: str | None = Field(default=None, alias="EDGE_AGENT_AI_MODEL_SHA256")
    ai_min_person_width: float = Field(
        default=0.01,
        gt=0.0,
        le=1.0,
        alias="EDGE_AGENT_AI_MIN_PERSON_WIDTH",
    )
    ai_min_person_height: float = Field(
        default=0.02,
        gt=0.0,
        le=1.0,
        alias="EDGE_AGENT_AI_MIN_PERSON_HEIGHT",
    )
    ai_min_person_area: float = Field(
        default=0.0002,
        gt=0.0,
        le=1.0,
        alias="EDGE_AGENT_AI_MIN_PERSON_AREA",
    )
    ai_duplicate_track_iou_threshold: float = Field(
        default=0.85,
        ge=0.0,
        le=1.0,
        alias="EDGE_AGENT_AI_DUPLICATE_TRACK_IOU_THRESHOLD",
    )
    ai_maximum_lost_track_seconds: float = Field(
        default=2.0,
        ge=0.0,
        le=60.0,
        alias="EDGE_AGENT_AI_MAXIMUM_LOST_TRACK_SECONDS",
    )
    ai_vehicle_confidence_threshold: float = Field(
        default=0.35,
        ge=0.0,
        le=1.0,
        alias="EDGE_AGENT_AI_VEHICLE_CONFIDENCE_THRESHOLD",
    )
    ai_vehicle_allowed_classes: str = Field(
        default="bicycle,motorcycle,car,bus,truck",
        alias="EDGE_AGENT_AI_VEHICLE_ALLOWED_CLASSES",
    )
    ai_min_vehicle_width: float = Field(
        default=0.015,
        gt=0.0,
        le=1.0,
        alias="EDGE_AGENT_AI_MIN_VEHICLE_WIDTH",
    )
    ai_min_vehicle_height: float = Field(
        default=0.015,
        gt=0.0,
        le=1.0,
        alias="EDGE_AGENT_AI_MIN_VEHICLE_HEIGHT",
    )
    ai_min_vehicle_area: float = Field(
        default=0.0002,
        gt=0.0,
        le=1.0,
        alias="EDGE_AGENT_AI_MIN_VEHICLE_AREA",
    )
    ai_vehicle_duplicate_track_iou_threshold: float = Field(
        default=0.82,
        ge=0.0,
        le=1.0,
        alias="EDGE_AGENT_AI_VEHICLE_DUPLICATE_TRACK_IOU_THRESHOLD",
    )
    ai_vehicle_maximum_lost_track_seconds: float = Field(
        default=3.0,
        ge=0.0,
        le=60.0,
        alias="EDGE_AGENT_AI_VEHICLE_MAXIMUM_LOST_TRACK_SECONDS",
    )
    nvidia_model_family: Literal["tao_rtdetr"] = Field(
        default="tao_rtdetr",
        alias="EDGE_AGENT_NVIDIA_MODEL_FAMILY",
    )
    nvidia_model_version: str = Field(
        default="unconfigured",
        min_length=1,
        max_length=120,
        alias="EDGE_AGENT_NVIDIA_MODEL_VERSION",
    )
    nvidia_dataset_version: str = Field(
        default="unconfigured",
        min_length=1,
        max_length=120,
        alias="EDGE_AGENT_NVIDIA_DATASET_VERSION",
    )
    nvidia_tensorrt_engine_path: Path | None = Field(
        default=None,
        alias="EDGE_AGENT_NVIDIA_TENSORRT_ENGINE_PATH",
    )
    nvidia_tao_export_path: Path | None = Field(
        default=None,
        alias="EDGE_AGENT_NVIDIA_TAO_EXPORT_PATH",
    )
    nvidia_label_map_path: Path | None = Field(
        default=None,
        alias="EDGE_AGENT_NVIDIA_LABEL_MAP_PATH",
    )
    nvidia_nvdcf_config_path: Path | None = Field(
        default=None,
        alias="EDGE_AGENT_NVIDIA_NVDCF_CONFIG_PATH",
    )
    nvidia_input_width: int = Field(
        default=960,
        ge=32,
        le=4096,
        alias="EDGE_AGENT_NVIDIA_INPUT_WIDTH",
    )
    nvidia_input_height: int = Field(
        default=544,
        ge=32,
        le=4096,
        alias="EDGE_AGENT_NVIDIA_INPUT_HEIGHT",
    )
    nvidia_precision: Literal["FP32", "FP16", "INT8"] = Field(
        default="FP16",
        alias="EDGE_AGENT_NVIDIA_PRECISION",
    )
    nvidia_batch_size: int = Field(
        default=1,
        ge=1,
        le=64,
        alias="EDGE_AGENT_NVIDIA_BATCH_SIZE",
    )
    nvidia_target_inference_fps: float = Field(
        default=4.0,
        gt=0.0,
        le=60.0,
        alias="EDGE_AGENT_NVIDIA_TARGET_INFERENCE_FPS",
    )
    nvidia_detection_interval: int = Field(
        default=0,
        ge=0,
        le=120,
        alias="EDGE_AGENT_NVIDIA_DETECTION_INTERVAL",
    )
    nvidia_gpu_device_id: int = Field(
        default=0,
        ge=0,
        le=32,
        alias="EDGE_AGENT_NVIDIA_GPU_DEVICE_ID",
    )
    nvidia_nms_threshold: float = Field(
        default=0.45,
        ge=0.0,
        le=1.0,
        alias="EDGE_AGENT_NVIDIA_NMS_THRESHOLD",
    )
    nvidia_class_mapping_json: str = Field(
        default="{}",
        alias="EDGE_AGENT_NVIDIA_CLASS_MAPPING_JSON",
    )
    nvidia_confidence_thresholds_json: str = Field(
        default="{}",
        alias="EDGE_AGENT_NVIDIA_CONFIDENCE_THRESHOLDS_JSON",
    )
    deepstream_metadata_endpoint: str = Field(
        default="http://127.0.0.1:8780",
        alias="EDGE_AGENT_DEEPSTREAM_METADATA_ENDPOINT",
    )
    deepstream_ipc_token: SecretStr | None = Field(
        default=None,
        alias="EDGE_AGENT_DEEPSTREAM_IPC_TOKEN",
    )
    deepstream_request_timeout_seconds: float = Field(
        default=1.0,
        gt=0.0,
        le=30.0,
        alias="EDGE_AGENT_DEEPSTREAM_REQUEST_TIMEOUT_SECONDS",
    )
    deepstream_stale_tolerance_ms: float = Field(
        default=100.0,
        ge=0.0,
        le=10_000.0,
        alias="EDGE_AGENT_DEEPSTREAM_STALE_TOLERANCE_MS",
    )
    deepstream_backoff_base_seconds: float = Field(
        default=0.25,
        gt=0.0,
        le=60.0,
        alias="EDGE_AGENT_DEEPSTREAM_BACKOFF_BASE_SECONDS",
    )
    deepstream_backoff_max_seconds: float = Field(
        default=5.0,
        gt=0.0,
        le=600.0,
        alias="EDGE_AGENT_DEEPSTREAM_BACKOFF_MAX_SECONDS",
    )
    pose_model_path: Path | None = Field(default=None, alias="EDGE_AGENT_POSE_MODEL_PATH")
    pose_model_checksum: str | None = Field(default=None, alias="EDGE_AGENT_POSE_MODEL_SHA256")

    # ---------------------------------------------------------------------------
    # Phase 10E: Fire/Smoke Detection Settings
    # ---------------------------------------------------------------------------
    fire_smoke_ai_enabled: bool = Field(default=False, alias="EDGE_AGENT_FIRE_SMOKE_AI_ENABLED")
    fire_smoke_model_path: Path | None = Field(
        default=None, alias="EDGE_AGENT_FIRE_SMOKE_MODEL_PATH"
    )
    fire_smoke_model_checksum: str | None = Field(
        default=None, alias="EDGE_AGENT_FIRE_SMOKE_MODEL_CHECKSUM"
    )
    fire_confidence_threshold: float = Field(
        default=0.5,
        ge=0.0,
        le=1.0,
        alias="EDGE_AGENT_FIRE_CONFIDENCE_THRESHOLD",
    )
    smoke_confidence_threshold: float = Field(
        default=0.45,
        ge=0.0,
        le=1.0,
        alias="EDGE_AGENT_SMOKE_CONFIDENCE_THRESHOLD",
    )
    fire_persistence_frames: int = Field(
        default=3,
        ge=1,
        alias="EDGE_AGENT_FIRE_PERSISTENCE_FRAMES",
    )
    smoke_persistence_frames: int = Field(
        default=5,
        ge=1,
        alias="EDGE_AGENT_SMOKE_PERSISTENCE_FRAMES",
    )
    fire_cooldown_seconds: float = Field(
        default=30.0,
        gt=0.0,
        alias="EDGE_AGENT_FIRE_COOLDOWN_SECONDS",
    )
    smoke_cooldown_seconds: float = Field(
        default=60.0,
        gt=0.0,
        alias="EDGE_AGENT_SMOKE_COOLDOWN_SECONDS",
    )

    # ---------------------------------------------------------------------------
    # Phase 10F: Fight Detection Settings
    # ---------------------------------------------------------------------------
    fight_ai_enabled: bool = Field(default=False, alias="EDGE_AGENT_FIGHT_AI_ENABLED")
    fight_model_path: Path | None = Field(default=None, alias="EDGE_AGENT_FIGHT_MODEL_PATH")
    fight_model_checksum: str | None = Field(default=None, alias="EDGE_AGENT_FIGHT_MODEL_CHECKSUM")
    fight_confidence_threshold: float = Field(
        default=0.6,
        ge=0.0,
        le=1.0,
        alias="EDGE_AGENT_FIGHT_CONFIDENCE_THRESHOLD",
    )
    fight_cooldown_seconds: float = Field(
        default=30.0,
        gt=0.0,
        alias="EDGE_AGENT_FIGHT_COOLDOWN_SECONDS",
    )
    fight_proximity_threshold: float = Field(
        default=0.15,  # normalized distance max between two bounding box centers
        alias="EDGE_AGENT_FIGHT_PROXIMITY_THRESHOLD",
    )
    fight_velocity_threshold: float = Field(
        default=0.2,  # velocity of boxes relative to each other
        alias="EDGE_AGENT_FIGHT_VELOCITY_THRESHOLD",
    )
    fight_buffer_duration_seconds: float = Field(
        default=3.0,
        alias="EDGE_AGENT_FIGHT_BUFFER_DURATION_SECONDS",
    )

    # Production multi-camera runtime. Profile values are conservative starting
    # envelopes and must be validated on target hardware before deployment.
    hardware_profile: str = Field(default="cpu-development", alias="EDGE_AGENT_HARDWARE_PROFILE")
    allow_provider_fallback: bool = Field(default=True, alias="EDGE_AGENT_ALLOW_PROVIDER_FALLBACK")
    model_warmup_runs: int = Field(default=1, ge=0, le=10, alias="EDGE_AGENT_MODEL_WARMUP_RUNS")
    inference_worker_count: int | None = Field(
        default=None, ge=1, le=32, alias="EDGE_AGENT_INFERENCE_WORKERS"
    )
    per_model_max_concurrency: int | None = Field(
        default=None, ge=1, le=16, alias="EDGE_AGENT_PER_MODEL_MAX_CONCURRENCY"
    )
    max_frame_buffer_bytes: int | None = Field(
        default=None, ge=1024 * 1024, alias="EDGE_AGENT_MAX_FRAME_BUFFER_BYTES"
    )
    onnx_gpu_memory_limit_bytes: int | None = Field(
        default=None,
        ge=256 * 1024 * 1024,
        alias="EDGE_AGENT_ONNX_GPU_MEMORY_LIMIT_BYTES",
    )
    stream_reconcile_interval_seconds: float = Field(
        default=10.0, gt=0, le=300, alias="EDGE_AGENT_STREAM_RECONCILE_INTERVAL_SECONDS"
    )
    health_report_interval_seconds: float = Field(
        default=30.0, gt=0, le=600, alias="EDGE_AGENT_HEALTH_REPORT_INTERVAL_SECONDS"
    )
    event_delivery_interval_seconds: float = Field(
        default=5.0, gt=0, le=300, alias="EDGE_AGENT_EVENT_DELIVERY_INTERVAL_SECONDS"
    )
    shutdown_timeout_seconds: float = Field(
        default=15.0, gt=0, le=120, alias="EDGE_AGENT_SHUTDOWN_TIMEOUT_SECONDS"
    )
    max_pending_events: int = Field(
        default=10_000, ge=1, le=1_000_000, alias="EDGE_AGENT_MAX_PENDING_EVENTS"
    )
    max_outbox_bytes: int = Field(
        default=512 * 1024 * 1024, ge=1024 * 1024, alias="EDGE_AGENT_MAX_OUTBOX_BYTES"
    )
    max_media_bytes: int = Field(
        default=2 * 1024 * 1024 * 1024, ge=1024 * 1024, alias="EDGE_AGENT_MAX_MEDIA_BYTES"
    )
    max_media_files: int = Field(default=20_000, ge=1, alias="EDGE_AGENT_MAX_MEDIA_FILES")
    min_free_disk_bytes: int = Field(
        default=1024 * 1024 * 1024, ge=0, alias="EDGE_AGENT_MIN_FREE_DISK_BYTES"
    )
    event_delivery_batch_size: int = Field(
        default=100, ge=1, le=1000, alias="EDGE_AGENT_EVENT_DELIVERY_BATCH_SIZE"
    )
    sent_event_retention_seconds: float = Field(
        default=86_400.0, ge=0, alias="EDGE_AGENT_SENT_EVENT_RETENTION_SECONDS"
    )

    @model_validator(mode="after")
    def enforce_production_model_integrity(self) -> EdgeSettings:
        from visionguard_edge.detectors.deepstream import validate_loopback_endpoint

        validate_loopback_endpoint(self.deepstream_metadata_endpoint)
        if self.recording_retry_max_seconds < self.recording_retry_base_seconds:
            raise ValueError("Recording maximum backoff must not be below its base backoff.")
        if self.deepstream_backoff_max_seconds < self.deepstream_backoff_base_seconds:
            raise ValueError("DeepStream maximum backoff must not be below its base backoff.")
        if self.local_control_enabled:
            token = (
                None
                if self.local_control_token is None
                else self.local_control_token.get_secret_value()
            )
            if token is None or len(token) < 32:
                raise ValueError(
                    "Enabled local control requires a token of at least 32 characters."
                )
            origins = {
                item.strip()
                for item in self.local_control_allowed_origins.split(",")
                if item.strip()
            }
            if not origins or "*" in origins:
                raise ValueError("Local control requires exact allowed browser origins.")
            has_cert = self.local_control_tls_cert_file is not None
            has_key = self.local_control_tls_key_file is not None
            if has_cert != has_key:
                raise ValueError("Local control TLS requires both certificate and key files.")
            if (
                self.environment.lower() not in {"development", "test"}
                and self.local_control_host not in {"127.0.0.1", "::1", "localhost"}
                and not has_cert
            ):
                raise ValueError("Non-loopback production local control requires TLS.")
        if self.environment.lower() not in {"development", "test"}:
            onnx_required = self.ai_enabled and (
                self.detector_provider in {"existing_onnx", "onnx_cpu", "openvino"}
                or self.allow_provider_fallback
            )
            required_models = (
                (onnx_required, self.ai_model_path, self.ai_model_sha256),
                (
                    self.fire_smoke_ai_enabled,
                    self.fire_smoke_model_path,
                    self.fire_smoke_model_checksum,
                ),
                (
                    self.fight_ai_enabled,
                    self.fight_model_path,
                    self.fight_model_checksum,
                ),
            )
            if any(
                enabled and (path is None or not checksum)
                for enabled, path, checksum in required_models
            ):
                raise ValueError(
                    "Enabled production ONNX models require a path and expected SHA-256."
                )
            if self.pose_model_path is not None and not self.pose_model_checksum:
                raise ValueError("The production pose ONNX model requires an expected SHA-256.")
            if self.hardware_profile == "nvidia-cuda" and self.onnx_gpu_memory_limit_bytes is None:
                raise ValueError("The production CUDA profile requires an ONNX GPU memory limit.")
        return self


@lru_cache
def get_settings() -> EdgeSettings:
    return EdgeSettings()
