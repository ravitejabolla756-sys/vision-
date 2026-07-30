from __future__ import annotations

import ipaddress
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal, Protocol
from urllib.parse import urlsplit

import httpx
from pydantic import BaseModel, ConfigDict, Field, SecretStr

from visionguard_edge.detection.contracts import (
    BoundingBox,
    Detection,
    DetectorInferenceError,
    DetectorNotAvailableError,
    DetectorProviderStatus,
    FramePacket,
    InferenceResult,
    ObjectDetector,
)
from visionguard_edge.detection.nvdcf import NvDCFTrackingAdapter, NvDCFTrackMetadata

NVIDIA_TARGET_CLASSES: tuple[str, ...] = (
    "person",
    "bicycle",
    "motorcycle",
    "scooter",
    "auto_rickshaw",
    "car",
    "van",
    "bus",
    "truck",
    "mini_truck",
)


class DeepStreamHealthPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["ready"]
    provider: Literal["nvidia_deepstream"]
    model_family: str = Field(min_length=1, max_length=120)
    model_version: str = Field(min_length=1, max_length=120)
    supported_classes: list[str] = Field(default_factory=list, max_length=256)


class DeepStreamBoundingBoxPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    x1: float = Field(ge=0.0, le=1.0)
    y1: float = Field(ge=0.0, le=1.0)
    x2: float = Field(ge=0.0, le=1.0)
    y2: float = Field(ge=0.0, le=1.0)


class DeepStreamObjectPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    class_id: int = Field(ge=0)
    class_name: str = Field(min_length=1, max_length=120)
    confidence: float = Field(ge=0.0, le=1.0)
    bounding_box: DeepStreamBoundingBoxPayload
    track_id: int | None = Field(default=None, ge=0)
    track_age_frames: int = Field(default=1, ge=0)
    confirmed: bool = True
    first_seen: float | None = None
    last_seen: float | None = None


class DeepStreamFrameRequest(BaseModel):
    """Metadata-only lookup; raw frame bytes and credentials are intentionally absent."""

    model_config = ConfigDict(extra="forbid")

    camera_id: uuid.UUID
    frame_id: int = Field(ge=0)
    captured_at: float
    source_frame_width: int = Field(gt=0)
    source_frame_height: int = Field(gt=0)


class DeepStreamFramePayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    camera_id: uuid.UUID
    frame_id: int = Field(ge=0)
    captured_at: float
    source_frame_width: int = Field(gt=0)
    source_frame_height: int = Field(gt=0)
    provider: Literal["nvidia_deepstream"]
    model_version: str = Field(min_length=1, max_length=120)
    inference_latency_ms: float = Field(ge=0.0)
    objects: list[DeepStreamObjectPayload] = Field(default_factory=list, max_length=10_000)


class DeepStreamMetadataClient(Protocol):
    def health(self) -> DeepStreamHealthPayload: ...

    def resolve(self, request: DeepStreamFrameRequest) -> DeepStreamFramePayload: ...


class LoopbackDeepStreamClient:
    """Bounded local HTTP client that exchanges metadata only."""

    def __init__(
        self,
        endpoint: str,
        *,
        timeout_seconds: float,
        token: SecretStr | None = None,
    ) -> None:
        self.endpoint = validate_loopback_endpoint(endpoint)
        self.timeout_seconds = timeout_seconds
        self._token = token

    def health(self) -> DeepStreamHealthPayload:
        payload = self._request("GET", "/v1/health", None)
        try:
            return DeepStreamHealthPayload.model_validate(payload)
        except Exception as exc:
            raise DetectorNotAvailableError(
                "The local DeepStream service returned an invalid health contract."
            ) from exc

    def resolve(self, request: DeepStreamFrameRequest) -> DeepStreamFramePayload:
        payload = self._request(
            "POST",
            "/v1/frames/metadata",
            request.model_dump(mode="json"),
        )
        try:
            return DeepStreamFramePayload.model_validate(payload)
        except Exception as exc:
            raise DetectorInferenceError(
                "The local DeepStream service returned invalid frame metadata."
            ) from exc

    def _request(
        self,
        method: str,
        path: str,
        payload: dict[str, object] | None,
    ) -> object:
        headers = {"Accept": "application/json"}
        if self._token is not None:
            headers["Authorization"] = f"Bearer {self._token.get_secret_value()}"
        try:
            response = httpx.request(
                method,
                f"{self.endpoint}{path}",
                json=payload,
                headers=headers,
                timeout=self.timeout_seconds,
            )
            response.raise_for_status()
            return response.json()
        except (httpx.HTTPError, ValueError) as exc:
            if method == "GET":
                raise DetectorNotAvailableError(
                    "The local DeepStream metadata service is unavailable."
                ) from exc
            raise DetectorInferenceError("The local DeepStream metadata request failed.") from exc


@dataclass(frozen=True, slots=True)
class NvidiaDeepStreamConfig:
    model_family: str
    model_version: str
    class_mapping: dict[str, str]
    confidence_thresholds: dict[str, float]
    stale_tolerance_ms: float = 100.0
    backoff_base_seconds: float = 0.25
    backoff_max_seconds: float = 5.0

    def __post_init__(self) -> None:
        if not self.model_family.strip() or not self.model_version.strip():
            raise ValueError("DeepStream model family and version are required.")
        if self.stale_tolerance_ms < 0:
            raise ValueError("DeepStream stale tolerance cannot be negative.")
        if not 0 < self.backoff_base_seconds <= self.backoff_max_seconds:
            raise ValueError("DeepStream backoff bounds are invalid.")
        if any(target not in NVIDIA_TARGET_CLASSES for target in self.class_mapping.values()):
            raise ValueError("DeepStream class mapping contains an unsupported canonical class.")
        if any(not 0.0 <= value <= 1.0 for value in self.confidence_thresholds.values()):
            raise ValueError("DeepStream class confidence thresholds must be normalized.")


@dataclass(slots=True)
class _CameraCircuit:
    failures: int = 0
    retry_at: float = 0.0


class NvidiaDeepStreamDetector(ObjectDetector):
    """Metadata-only adapter for an independently supervised local DeepStream runtime."""

    def __init__(
        self,
        *,
        client: DeepStreamMetadataClient,
        config: NvidiaDeepStreamConfig,
        tracker: NvDCFTrackingAdapter | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.client = client
        self.config = config
        self.tracker = tracker or NvDCFTrackingAdapter()
        self.clock = clock
        self._health: DeepStreamHealthPayload | None = None
        self._circuits: dict[uuid.UUID, _CameraCircuit] = {}

    @property
    def name(self) -> str:
        return self.config.model_family

    @property
    def version(self) -> str:
        return self.config.model_version

    @property
    def provider_name(self) -> str:
        return "nvidia_deepstream"

    @property
    def provider_status(self) -> DetectorProviderStatus:
        mapped_supported = self._mapped_supported_classes()
        return DetectorProviderStatus(
            configured_provider=self.provider_name,
            active_provider=self.provider_name if self._health is not None else "unavailable",
            available=self._health is not None,
            fallback_used=False,
            reason=None if self._health is not None else "deepstream_service_unavailable",
            model_name=self.name,
            model_version=self.version,
            supported_classes=mapped_supported,
            unsupported_classes=tuple(
                item for item in NVIDIA_TARGET_CLASSES if item not in mapped_supported
            ),
        )

    def load(self) -> None:
        health = self.client.health()
        if health.model_family != self.config.model_family:
            raise DetectorNotAvailableError(
                "The local DeepStream service model family does not match configuration."
            )
        if health.model_version != self.config.model_version:
            raise DetectorNotAvailableError(
                "The local DeepStream service model version does not match configuration."
            )
        self._health = health

    def detect(self, packet: FramePacket) -> InferenceResult:
        if self._health is None:
            self.load()
        circuit = self._circuits.setdefault(packet.camera_id, _CameraCircuit())
        if circuit.retry_at > self.clock():
            raise DetectorInferenceError(
                "DeepStream metadata is temporarily unavailable for this camera."
            )
        request = DeepStreamFrameRequest(
            camera_id=packet.camera_id,
            frame_id=packet.sequence_number,
            captured_at=packet.captured_at,
            source_frame_width=packet.width,
            source_frame_height=packet.height,
        )
        try:
            payload = self.client.resolve(request)
            self._validate_frame(payload, request)
        except (DetectorInferenceError, DetectorNotAvailableError):
            self._record_failure(circuit)
            raise
        circuit.failures = 0
        circuit.retry_at = 0.0

        detections: list[Detection] = []
        raw_tracks: list[NvDCFTrackMetadata] = []
        warnings: set[str] = set()
        for item in payload.objects:
            original_class = _normalize_class_name(item.class_name)
            canonical_class = self.config.class_mapping.get(original_class)
            if canonical_class is None and original_class in NVIDIA_TARGET_CLASSES:
                canonical_class = original_class
            if canonical_class is None:
                warnings.add(f"unmapped_class:{original_class}")
                continue
            threshold = self.config.confidence_thresholds.get(canonical_class, 0.0)
            if item.confidence < threshold:
                continue
            box = BoundingBox(
                x1=item.bounding_box.x1,
                y1=item.bounding_box.y1,
                x2=item.bounding_box.x2,
                y2=item.bounding_box.y2,
            )
            detection = Detection(
                class_id=item.class_id,
                class_name=canonical_class,
                original_model_class=original_class,
                confidence=item.confidence,
                bounding_box=box,
                track_id=item.track_id,
                camera_id=packet.camera_id,
                centroid=((box.x1 + box.x2) / 2.0, (box.y1 + box.y2) / 2.0),
                frame_timestamp=packet.captured_at,
                captured_at=packet.captured_at,
                source_frame_width=packet.width,
                source_frame_height=packet.height,
                frame_id=packet.sequence_number,
                inference_latency_ms=payload.inference_latency_ms,
                provider_name=self.provider_name,
                model_version=self.version,
            )
            detections.append(detection)
            if item.track_id is not None:
                raw_tracks.append(
                    NvDCFTrackMetadata(
                        track_id=item.track_id,
                        class_id=item.class_id,
                        original_model_class=original_class,
                        canonical_class=canonical_class,
                        confidence=item.confidence,
                        bounding_box=box,
                        track_age_frames=item.track_age_frames,
                        confirmed=item.confirmed,
                        first_seen=item.first_seen,
                        last_seen=item.last_seen,
                    )
                )
        tracks = self.tracker.update(
            camera_id=packet.camera_id,
            frame_id=packet.sequence_number,
            captured_at=packet.captured_at,
            tracks=tuple(raw_tracks),
        )
        return InferenceResult(
            camera_id=packet.camera_id,
            frame_timestamp=packet.captured_at,
            model_name=self.name,
            model_version=self.version,
            inference_duration_ms=payload.inference_latency_ms,
            detections=tuple(detections),
            warnings=tuple(sorted(warnings)),
            provider_name=self.provider_name,
            tracked_objects=tracks,
        )

    def backoff_snapshot(self, camera_id: uuid.UUID) -> dict[str, float | int]:
        circuit = self._circuits.get(camera_id, _CameraCircuit())
        return {"failures": circuit.failures, "retry_at": circuit.retry_at}

    def reset_camera(self, camera_id: uuid.UUID) -> None:
        self.tracker.reset_camera(camera_id)
        self._circuits.pop(camera_id, None)

    def _validate_frame(
        self,
        payload: DeepStreamFramePayload,
        request: DeepStreamFrameRequest,
    ) -> None:
        if payload.camera_id != request.camera_id or payload.frame_id != request.frame_id:
            raise DetectorInferenceError("DeepStream metadata does not match the current frame.")
        if (
            payload.source_frame_width != request.source_frame_width
            or payload.source_frame_height != request.source_frame_height
        ):
            raise DetectorInferenceError("DeepStream metadata dimensions do not match the frame.")
        tolerance_seconds = self.config.stale_tolerance_ms / 1000.0
        if abs(payload.captured_at - request.captured_at) > tolerance_seconds:
            raise DetectorInferenceError("DeepStream metadata is stale for the current frame.")
        if payload.model_version != self.version:
            raise DetectorInferenceError("DeepStream frame metadata used an unexpected model.")

    def _record_failure(self, circuit: _CameraCircuit) -> None:
        circuit.failures += 1
        delay = min(
            self.config.backoff_max_seconds,
            self.config.backoff_base_seconds * (2 ** min(circuit.failures - 1, 10)),
        )
        circuit.retry_at = self.clock() + delay

    def _mapped_supported_classes(self) -> tuple[str, ...]:
        if self._health is None:
            return ()
        mapped: set[str] = set()
        for value in self._health.supported_classes:
            original = _normalize_class_name(value)
            canonical = self.config.class_mapping.get(original)
            if canonical is None and original in NVIDIA_TARGET_CLASSES:
                canonical = original
            if canonical is not None:
                mapped.add(canonical)
        return tuple(sorted(mapped))


def validate_loopback_endpoint(endpoint: str) -> str:
    parsed = urlsplit(endpoint.rstrip("/"))
    if parsed.scheme not in {"http", "https"} or parsed.hostname is None:
        raise ValueError("DeepStream metadata endpoint must be loopback HTTP or HTTPS.")
    if parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise ValueError("DeepStream metadata endpoint cannot contain credentials or query data.")
    hostname = parsed.hostname.lower()
    is_loopback = hostname == "localhost"
    if not is_loopback:
        try:
            is_loopback = ipaddress.ip_address(hostname).is_loopback
        except ValueError:
            is_loopback = False
    if not is_loopback:
        raise ValueError("DeepStream metadata endpoint must remain on loopback.")
    return endpoint.rstrip("/")


def _normalize_class_name(value: str) -> str:
    return value.strip().lower().replace("-", "_").replace(" ", "_")
