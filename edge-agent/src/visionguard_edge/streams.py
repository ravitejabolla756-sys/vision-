from __future__ import annotations

import random
import socket
import sys
import threading
import time
import uuid
from collections.abc import Callable, Collection
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

from visionguard_edge import __version__
from visionguard_edge.client import EdgeApiClient, EdgeClientError
from visionguard_edge.config import get_settings
from visionguard_edge.config_cache import ConfigCacheStore
from visionguard_edge.credentials import (
    CameraCredentialStore,
    CredentialNotFoundError,
)
from visionguard_edge.detection.contracts import (
    Detection,
    FramePacket,
    ObjectDetector,
    PoseDetector,
    TrackedObjectState,
    ZoneEvent,
)
from visionguard_edge.detection.counting import (
    MultiCameraObjectCounter,
    MultiClassCountSnapshot,
)
from visionguard_edge.detection.fall_state import FallStateMachine
from visionguard_edge.detection.fight import FightDetectorFusion
from visionguard_edge.detection.fire_smoke import FireSmokeDetectorVerifier
from visionguard_edge.detection.multiclass import filter_multiclass_detections
from visionguard_edge.detection.multiclass_config import (
    MultiClassCameraConfig,
    camera_multiclass_config,
)
from visionguard_edge.detection.people import (
    PeopleCounter,
    PeopleSnapshot,
    PersonDetectionFilterConfig,
    TrackerQualityConfig,
    camera_people_config,
    filter_person_detections,
    suppress_duplicate_tracks,
)
from visionguard_edge.detection.rules import ZoneRuleEngine
from visionguard_edge.detection.trackers import ByteTrackTracker
from visionguard_edge.detection.vehicle import (
    VehicleCounter,
    VehicleDetectionFilterConfig,
    VehicleSnapshot,
    VehicleTrackerQualityConfig,
    camera_vehicle_config,
    filter_vehicle_detections,
    parse_vehicle_classes,
    suppress_duplicate_vehicle_tracks,
)
from visionguard_edge.detectors.factory import select_object_detector
from visionguard_edge.detectors.null_detector import NullObjectDetector, NullPoseDetector
from visionguard_edge.detectors.onnx_person import OnnxObjectDetector
from visionguard_edge.detectors.onnx_pose import OnnxPoseDetector
from visionguard_edge.event_outbox import (
    EventOutbox,
    EventOutboxCapacityError,
    EventOutboxError,
    default_outbox_path,
)
from visionguard_edge.hardware import hardware_profile
from visionguard_edge.identity import DeviceIdentity
from visionguard_edge.resources import BoundedMediaStore, ResourceLimitError
from visionguard_edge.rtsp import (
    FFmpegStreamReader,
    LatestFrameBuffer,
    LocalFrame,
    StreamReader,
    StreamReaderError,
)

StreamReaderFactory = Callable[[], StreamReader]


@dataclass(frozen=True, slots=True)
class CameraWorkSpec:
    camera_id: uuid.UUID
    priority: int
    model_key: str
    target_inference_fps: float | None = None


@dataclass(slots=True)
class BackoffState:
    base_seconds: float
    max_seconds: float
    jitter: Callable[[], float] = random.random
    attempt: int = 0

    def next_delay(self) -> float:
        delay = min(self.max_seconds, self.base_seconds * (2**self.attempt))
        jitter_window = min(delay * 0.25, max(0.0, self.max_seconds - delay))
        self.attempt += 1
        return float(delay + (jitter_window * self.jitter()))

    def reset(self) -> None:
        self.attempt = 0


@dataclass(slots=True)
class CameraStreamSession:
    camera_id: uuid.UUID
    reader: StreamReader
    backoff: BackoffState
    frame_buffer: LatestFrameBuffer = field(default_factory=LatestFrameBuffer)
    sequence: int = 0
    running: bool = False
    next_retry_at: float = 0.0
    reconnect_count: int = 0
    last_error_code: str | None = None
    tracker: ByteTrackTracker | None = None
    vehicle_tracker: ByteTrackTracker | None = None
    object_tracker: ByteTrackTracker | None = None
    fall_state_machine: FallStateMachine | None = None
    fight_fusion: FightDetectorFusion | None = None
    fire_smoke_verifier: FireSmokeDetectorVerifier | None = None
    people_counter: PeopleCounter = field(default_factory=PeopleCounter)
    last_people_snapshot: PeopleSnapshot | None = None
    last_people_tracks: tuple[TrackedObjectState, ...] = ()
    vehicle_counter: VehicleCounter = field(default_factory=VehicleCounter)
    last_vehicle_snapshot: VehicleSnapshot | None = None
    last_vehicle_tracks: tuple[TrackedObjectState, ...] = ()
    last_object_snapshot: MultiClassCountSnapshot | None = None
    last_object_tracks: tuple[TrackedObjectState, ...] = ()
    reported_process_leaks: int = 0

    def stop(self) -> int:
        self.reader.stop()
        self.running = False
        total_leaks = int(getattr(self.reader, "process_leak_count", 0))
        new_leaks = max(0, total_leaks - self.reported_process_leaks)
        self.reported_process_leaks = total_leaks
        return new_leaks


class CameraStreamManager:
    def __init__(
        self,
        *,
        identity: DeviceIdentity,
        client: EdgeApiClient,
        config_cache: ConfigCacheStore,
        credential_store: CameraCredentialStore,
        reader_factory: StreamReaderFactory,
        max_streams: int,
        backoff_base_seconds: float,
        backoff_max_seconds: float,
        clock: Callable[[], float] = time.monotonic,
        jitter: Callable[[], float] = random.random,
        event_outbox: EventOutbox | None = None,
        media_store: BoundedMediaStore | None = None,
    ) -> None:
        self.identity = identity
        self.client = client
        self.config_cache = config_cache
        self.credential_store = credential_store
        self.reader_factory = reader_factory
        self.max_streams = max_streams
        self.backoff_base_seconds = backoff_base_seconds
        self.backoff_max_seconds = backoff_max_seconds
        self.clock = clock
        self.jitter = jitter
        self.sessions: dict[uuid.UUID, CameraStreamSession] = {}
        self.last_config_revision: int | None = None
        self._session_lock = threading.RLock()
        self.resource_drop_count = 0
        self.ffmpeg_process_leaks = 0
        self.object_counter = MultiCameraObjectCounter()

        # Rule engine and bounded local evidence/outbox resources.
        self.zone_rule_engine = ZoneRuleEngine()
        settings = get_settings()
        self.event_outbox = event_outbox or EventOutbox(
            settings.outbox_path or default_outbox_path(),
            max_pending_events=settings.max_pending_events,
            max_storage_bytes=settings.max_outbox_bytes,
        )
        self.media_store = media_store or BoundedMediaStore(
            Path(self.event_outbox.path).parent / "media",
            max_storage_bytes=settings.max_media_bytes,
            max_files=settings.max_media_files,
            min_free_disk_bytes=settings.min_free_disk_bytes,
        )

        # Initialize shared AI detectors using the selected provider policy.
        profile = hardware_profile(settings.hardware_profile)
        candidate_thresholds = [
            settings.ai_confidence_threshold,
            settings.ai_vehicle_confidence_threshold,
        ]
        cached_config = self.config_cache.load()
        if cached_config is not None:
            candidate_thresholds.extend(
                threshold
                for camera in cached_config.cameras
                if camera.object_counting is not None
                for threshold in camera.object_counting.confidence_thresholds.values()
            )
        detector_candidate_floor = max(
            settings.ai_candidate_confidence_floor,
            min(candidate_thresholds),
        )
        detector_selection = select_object_detector(
            settings,
            candidate_confidence_floor=detector_candidate_floor,
            profile_provider_order=profile.provider_priority,
        )
        self.person_detector = detector_selection.detector
        self.detector_status = detector_selection.status

        pose_path = settings.pose_model_path
        self.pose_detector: PoseDetector
        if settings.ai_enabled and pose_path and Path(pose_path).is_file():
            from visionguard_edge.detection.contracts import ModelDescriptor

            desc = ModelDescriptor(
                model_name="yolov8n-pose",
                model_version="1.0.0",
                model_path=str(pose_path),
                expected_sha256=settings.pose_model_checksum,
                input_width=settings.ai_input_width,
                input_height=settings.ai_input_height,
            )
            self.pose_detector = OnnxPoseDetector(
                desc,
                provider_order=profile.provider_priority,
                allow_fallback=settings.allow_provider_fallback,
                gpu_memory_limit_bytes=settings.onnx_gpu_memory_limit_bytes,
                warm_up_runs=settings.model_warmup_runs,
            )
            self.pose_detector.load()
        else:
            self.pose_detector = NullPoseDetector()

        fs_path = settings.fire_smoke_model_path
        self.fire_smoke_detector: ObjectDetector
        if settings.fire_smoke_ai_enabled and fs_path and Path(fs_path).is_file():
            from visionguard_edge.detection.contracts import ModelDescriptor

            desc = ModelDescriptor(
                model_name="fire_smoke",
                model_version="1.0.0",
                model_path=str(fs_path),
                expected_sha256=settings.fire_smoke_model_checksum,
                input_width=settings.ai_input_width,
                input_height=settings.ai_input_height,
            )
            self.fire_smoke_detector = OnnxObjectDetector(
                desc,
                confidence_threshold=min(
                    settings.fire_confidence_threshold,
                    settings.smoke_confidence_threshold,
                ),
                nms_threshold=settings.ai_nms_threshold,
                provider_order=profile.provider_priority,
                allow_fallback=settings.allow_provider_fallback,
                gpu_memory_limit_bytes=settings.onnx_gpu_memory_limit_bytes,
                warm_up_runs=settings.model_warmup_runs,
            )
            self.fire_smoke_detector.load()
        else:
            self.fire_smoke_detector = NullObjectDetector()

    def submit_runtime_heartbeat(
        self, *, uptime_seconds: int, queue_depth: int, health_status: str
    ) -> bool:
        try:
            self.client.heartbeat(
                self.identity,
                agent_version=__version__,
                platform=sys.platform,
                hostname=socket.gethostname(),
                uptime_seconds=uptime_seconds,
                queue_depth=queue_depth,
                health_status=health_status,
            )
        except EdgeClientError:
            return False
        return True

    def sync_config(self) -> bool:
        cached = self.config_cache.load()
        since_version = None if cached is None else cached.config_revision
        try:
            result = self.client.fetch_config(self.identity, since_version=since_version)
        except EdgeClientError:
            return False
        if result.unchanged:
            return False
        cache = ConfigCacheStore.from_cloud_payload(result.model_dump(mode="json"))
        return self.config_cache.save(cache)

    def configured_work(self) -> list[CameraWorkSpec]:
        cached = self.config_cache.load()
        if cached is None:
            return []
        priorities = {
            "fire_smoke": 100,
            "fall": 90,
            "fight": 80,
            "intrusion": 70,
            "helmet": 60,
            "people": 50,
            "vehicle": 40,
        }
        work: list[CameraWorkSpec] = []
        for camera in cached.cameras:
            if camera.status == "disabled":
                continue
            priority = max(
                (priorities.get(item.detection_pack, 10) for item in camera.model_assignments),
                default=10,
            )
            model_versions = ",".join(
                sorted(f"{item.model_type}:{item.version}" for item in camera.model_assignments)
            )
            work.append(
                CameraWorkSpec(
                    camera_id=uuid.UUID(camera.id),
                    priority=priority,
                    model_key=model_versions or self.person_detector.name,
                    target_inference_fps=(
                        None
                        if camera.object_counting is None
                        else camera.object_counting.target_inference_fps
                    ),
                )
            )
        return sorted(work, key=lambda item: (-item.priority, str(item.camera_id)))

    def capture_camera_once(
        self, camera_id: uuid.UUID
    ) -> tuple[dict[str, object], LocalFrame | None]:
        existing_session = self.sessions.get(camera_id)
        previous_sequence = -1 if existing_session is None else existing_session.sequence
        report = self._ensure_camera(camera_id, read_frames=True, process_ai=False)
        session = self.sessions.get(camera_id)
        if session is None or session.sequence == previous_sequence:
            return report, None
        return report, session.frame_buffer.latest()

    def process_scheduled_frame(self, camera_id: uuid.UUID, frame: LocalFrame) -> None:
        session = self.sessions.get(camera_id)
        if session is None or not session.running:
            return
        if get_settings().ai_enabled:
            self._run_ai_processing(session, frame)

    def stop_camera(self, camera_id: uuid.UUID) -> None:
        self._stop_session(camera_id)

    def build_health_report(
        self, camera_id: uuid.UUID, status: str, error_code: str | None
    ) -> dict[str, object]:
        return self._health(camera_id, status, error_code)

    def submit_health(self, reports: list[dict[str, object]]) -> int:
        if not reports:
            return 0
        try:
            return self.client.submit_camera_health(self.identity, reports=reports).accepted_count
        except EdgeClientError:
            return 0

    def session_snapshot(self) -> dict[str, object]:
        sessions = list(self.sessions.values())
        return {
            "active_streams": sum(1 for item in sessions if item.running),
            "reconnects": sum(item.reconnect_count for item in sessions),
            "ffmpeg_processes": sum(
                1 for item in sessions if getattr(item.reader, "process_running", lambda: False)()
            ),
            "resource_drops": self.resource_drop_count,
            "ffmpeg_process_leaks": self.ffmpeg_process_leaks,
        }

    def local_camera_state(
        self, camera_id: uuid.UUID
    ) -> tuple[LocalFrame | None, dict[str, object]]:
        """Return bounded local-only preview data with session-local anonymous track IDs."""
        with self._session_lock:
            cached = self.config_cache.load()
            configured = cached is not None and any(
                uuid.UUID(camera.id) == camera_id for camera in cached.cameras
            )
            if not configured:
                raise KeyError("camera_not_configured")
            session = self.sessions.get(camera_id)
            if session is None:
                return None, {
                    "status": "offline",
                    "people": None,
                    "vehicles": None,
                    "objects": None,
                    "boxes": [],
                }
            people = session.last_people_snapshot
            vehicles = session.last_vehicle_snapshot
            objects = session.last_object_snapshot
            display_tracks = (
                session.last_object_tracks
                if session.last_object_snapshot is not None
                else (*session.last_people_tracks, *session.last_vehicle_tracks)
            )
            boxes = [
                {
                    "class_name": track.class_name,
                    "original_model_class": (track.original_model_class or track.class_name),
                    "track_id": track.track_id,
                    "confidence": track.confidence,
                    "box": {
                        "x1": track.bounding_box.x1,
                        "y1": track.bounding_box.y1,
                        "x2": track.bounding_box.x2,
                        "y2": track.bounding_box.y2,
                    },
                }
                for track in display_tracks
                if not track.is_lost and track.confirmed
            ]
            telemetry: dict[str, object] = {
                "status": "online" if session.running else "offline",
                "people": None
                if people is None
                else {
                    "visible": people.visible_person_count,
                    "entries": people.entries,
                    "exits": people.exits,
                    "occupancy": people.estimated_occupancy,
                },
                "vehicles": None
                if vehicles is None
                else {
                    "visible": vehicles.currently_visible,
                    "by_class": vehicles.visible_by_class,
                    "by_class_direction": vehicles.line_counts_by_class_direction,
                },
                "objects": None
                if objects is None
                else {
                    "visible_now": objects.visible_now,
                    "cumulative_unique": objects.cumulative_unique,
                    "entered": objects.entered,
                    "exited": objects.exited,
                    "persistence": "memory_only_gate_17_1",
                },
                "boxes": boxes,
            }
            return session.frame_buffer.latest(), telemetry

    def reconcile_once(self, *, read_frames: bool = True) -> dict[str, object]:
        cached = self.config_cache.load()
        if cached is None:
            return {"status": "no_config", "reports_sent": 0, "active_streams": 0}

        revision_changed = (
            self.last_config_revision is not None
            and cached.config_revision != self.last_config_revision
        )
        if revision_changed:
            for camera_id in list(self.sessions):
                self._stop_session(camera_id)
        self.last_config_revision = cached.config_revision

        configured_ids = [
            uuid.UUID(camera.id) for camera in cached.cameras if camera.status != "disabled"
        ]
        configured_set = set(configured_ids)
        for camera_id in set(self.sessions) - configured_set:
            self._stop_session(camera_id)

        reports: list[dict[str, object]] = []
        active_count = 0
        for camera_id in configured_ids:
            if active_count >= self.max_streams:
                reports.append(self._health(camera_id, "degraded", "stream_limit_exceeded"))
                continue
            reports.append(self._ensure_camera(camera_id, read_frames=read_frames))
            if self.sessions.get(camera_id, None) is not None:
                active_count += 1

        sent = 0
        if reports:
            try:
                result = self.client.submit_camera_health(self.identity, reports=reports)
                sent = result.accepted_count
            except EdgeClientError:
                sent = 0
        return {
            "status": "ok",
            "reports_sent": sent,
            "report_count": len(reports),
            "active_streams": len(self.sessions),
        }

    def shutdown(self) -> None:
        for camera_id in list(self.sessions):
            self._stop_session(camera_id)

    def _ensure_camera(
        self,
        camera_id: uuid.UUID,
        *,
        read_frames: bool,
        process_ai: bool = True,
    ) -> dict[str, object]:
        try:
            credential = self.credential_store.get(camera_id)
        except CredentialNotFoundError:
            self._stop_session(camera_id)
            return self._health(camera_id, "offline", "credentials_missing")

        session = self.sessions.get(camera_id)
        if session is None:
            settings = get_settings()
            multiclass_config = self._multiclass_config(camera_id)
            session = CameraStreamSession(
                camera_id=camera_id,
                reader=self.reader_factory(),
                backoff=BackoffState(
                    base_seconds=self.backoff_base_seconds,
                    max_seconds=self.backoff_max_seconds,
                    jitter=self.jitter,
                ),
                tracker=ByteTrackTracker(
                    track_thresh=settings.ai_confidence_threshold,
                    camera_id=camera_id,
                ),
                vehicle_tracker=ByteTrackTracker(
                    track_thresh=settings.ai_vehicle_confidence_threshold,
                    max_lost_frames=max(
                        1,
                        int(
                            settings.ai_vehicle_maximum_lost_track_seconds
                            * settings.ai_inference_fps
                        ),
                    ),
                    camera_id=camera_id,
                ),
                object_tracker=(
                    ByteTrackTracker(
                        track_thresh=multiclass_config.tracking.confidence_floor,
                        max_lost_frames=multiclass_config.tracking.maximum_lost_frames,
                        camera_id=camera_id,
                        minimum_confirmed_hits=(multiclass_config.tracking.confirmation_hits),
                        class_lock_hits=multiclass_config.tracking.class_lock_hits,
                        centroid_history_size=(multiclass_config.tracking.centroid_history_size),
                    )
                    if multiclass_config.counting.enabled
                    else None
                ),
                fall_state_machine=FallStateMachine(),
                fight_fusion=FightDetectorFusion(
                    proximity_threshold=settings.fight_proximity_threshold,
                    velocity_threshold=settings.fight_velocity_threshold,
                    buffer_duration=settings.fight_buffer_duration_seconds,
                    cooldown=settings.fight_cooldown_seconds,
                    confidence_threshold=settings.fight_confidence_threshold,
                ),
                fire_smoke_verifier=FireSmokeDetectorVerifier(
                    fire_persistence=settings.fire_persistence_frames,
                    smoke_persistence=settings.smoke_persistence_frames,
                    fire_cooldown=settings.fire_cooldown_seconds,
                    smoke_cooldown=settings.smoke_cooldown_seconds,
                ),
            )
            self.sessions[camera_id] = session

        if session.next_retry_at > self.clock():
            return self._health(
                camera_id,
                "degraded",
                session.last_error_code or "connection_timeout",
            )

        try:
            observed_fps: float | None = None
            if not session.running:
                probe = session.reader.probe(credential)
                session.reader.start(credential, probe)
                session.running = True
                session.last_error_code = None
                session.backoff.reset()
                observed_fps = probe.observed_fps

                # Reset tracking state on stream start/restart
                if session.tracker:
                    session.tracker.reset()
                session.people_counter.reset_camera(session.camera_id)
                session.last_people_snapshot = None
                session.vehicle_counter.reset_camera(session.camera_id)
                session.last_vehicle_snapshot = None
                if session.vehicle_tracker:
                    session.vehicle_tracker.reset()
                if session.object_tracker:
                    session.object_tracker.reset(preserve_id_sequence=True)
                session.last_object_snapshot = None
                session.last_object_tracks = ()
                self.zone_rule_engine.reset_camera(session.camera_id)
                if session.fall_state_machine:
                    session.fall_state_machine.reset()
                if session.fight_fusion:
                    session.fight_fusion.reset()
                if session.fire_smoke_verifier:
                    session.fire_smoke_verifier.reset()
                reset_provider_camera = getattr(self.person_detector, "reset_camera", None)
                if callable(reset_provider_camera):
                    reset_provider_camera(session.camera_id)

            if read_frames:
                session.sequence += 1
                frame = session.reader.read_frame(camera_id, session.sequence)
                session.frame_buffer.push(frame)

                settings = get_settings()
                if settings.ai_enabled and process_ai:
                    self._run_ai_processing(session, frame)

            return self._health(
                camera_id,
                "online",
                None,
                observed_fps=observed_fps,
                people_snapshot=session.last_people_snapshot,
                vehicle_snapshot=session.last_vehicle_snapshot,
                object_snapshot=session.last_object_snapshot,
                detector_version=self.person_detector.version,
            )
        except StreamReaderError as exc:
            self.ffmpeg_process_leaks += session.stop()
            session.reconnect_count += 1
            session.last_error_code = exc.code
            session.next_retry_at = self.clock() + session.backoff.next_delay()
            return self._health(camera_id, "degraded", exc.code)

    def _stop_session(self, camera_id: uuid.UUID) -> None:
        session = self.sessions.pop(camera_id, None)
        if session is not None:
            self.ffmpeg_process_leaks += session.stop()
        reset_provider_camera = getattr(self.person_detector, "reset_camera", None)
        if callable(reset_provider_camera):
            reset_provider_camera(camera_id)
        self.object_counter.reset_camera(camera_id)

    def _multiclass_config(self, camera_id: uuid.UUID) -> MultiClassCameraConfig:
        settings = get_settings()
        cached = self.config_cache.load()
        cached_camera = (
            None
            if cached is None
            else next(
                (camera for camera in cached.cameras if uuid.UUID(camera.id) == camera_id),
                None,
            )
        )
        return camera_multiclass_config(
            cached_camera,
            default_person_confidence=settings.ai_confidence_threshold,
            default_vehicle_confidence=settings.ai_vehicle_confidence_threshold,
            default_person_area=settings.ai_min_person_area,
            default_vehicle_area=settings.ai_min_vehicle_area,
            default_inference_fps=settings.ai_inference_fps,
            default_lost_seconds=max(
                settings.ai_maximum_lost_track_seconds,
                settings.ai_vehicle_maximum_lost_track_seconds,
            ),
        )

    def _run_ai_processing(
        self,
        session: CameraStreamSession,
        frame: LocalFrame,
    ) -> None:
        cached = self.config_cache.load()
        if cached is None:
            return

        packet = FramePacket.from_local_frame(frame)
        timestamp = frame.captured_utc
        settings = get_settings()
        cached_camera = next(
            (camera for camera in cached.cameras if uuid.UUID(camera.id) == session.camera_id),
            None,
        )
        camera_zones = [] if cached_camera is None else cached_camera.zones
        people_config = camera_people_config(
            cached_camera,
            default_confidence=settings.ai_confidence_threshold,
            default_detection=PersonDetectionFilterConfig(
                confidence_threshold=settings.ai_confidence_threshold,
                minimum_width=settings.ai_min_person_width,
                minimum_height=settings.ai_min_person_height,
                minimum_area=settings.ai_min_person_area,
            ),
            default_tracker=TrackerQualityConfig(
                duplicate_iou_threshold=settings.ai_duplicate_track_iou_threshold,
                maximum_lost_seconds=settings.ai_maximum_lost_track_seconds,
            ),
        )
        vehicle_allowed_classes = parse_vehicle_classes(settings.ai_vehicle_allowed_classes)
        vehicle_config = camera_vehicle_config(
            cached_camera,
            default_confidence=settings.ai_vehicle_confidence_threshold,
            default_allowed_classes=vehicle_allowed_classes,
            default_detection=VehicleDetectionFilterConfig(
                confidence_threshold=settings.ai_vehicle_confidence_threshold,
                allowed_classes=vehicle_allowed_classes,
                minimum_width=settings.ai_min_vehicle_width,
                minimum_height=settings.ai_min_vehicle_height,
                minimum_area=settings.ai_min_vehicle_area,
            ),
            default_tracker=VehicleTrackerQualityConfig(
                duplicate_iou_threshold=settings.ai_vehicle_duplicate_track_iou_threshold,
                maximum_lost_seconds=settings.ai_vehicle_maximum_lost_track_seconds,
            ),
        )

        inference_res = self.person_detector.detect(packet)
        person_detections = filter_person_detections(
            tuple(d for d in inference_res.detections if d.class_name == "person"),
            people_config.detection,
        )
        vehicle_detections = filter_vehicle_detections(
            inference_res.detections,
            vehicle_config.detection,
        )
        multiclass_config = self._multiclass_config(session.camera_id)
        object_detections = filter_multiclass_detections(
            inference_res.detections,
            multiclass_config.detection,
        )

        pose_path = settings.pose_model_path
        pose_enabled = pose_path is not None and Path(pose_path).is_file()
        if pose_enabled and person_detections:
            try:
                pose_res = self.pose_detector.estimate_pose(packet, person_detections)
                pose_by_box = {}
                for detection in pose_res.detections:
                    if detection.keypoints:
                        box = detection.bounding_box
                        pose_by_box[(box.x1, box.y1, box.x2, box.y2)] = detection.keypoints

                updated_persons = []
                for detection in person_detections:
                    box = detection.bounding_box
                    bbox_key = (box.x1, box.y1, box.x2, box.y2)
                    if bbox_key in pose_by_box:
                        from visionguard_edge.detection.contracts import Detection

                        detection = Detection(
                            class_id=detection.class_id,
                            class_name=detection.class_name,
                            confidence=detection.confidence,
                            bounding_box=detection.bounding_box,
                            track_id=detection.track_id,
                            attributes=detection.attributes,
                            keypoints=pose_by_box[bbox_key],
                            original_model_class=detection.original_model_class,
                            camera_id=detection.camera_id,
                            centroid=detection.centroid,
                            frame_timestamp=detection.frame_timestamp,
                            captured_at=detection.captured_at,
                            source_frame_width=detection.source_frame_width,
                            source_frame_height=detection.source_frame_height,
                            frame_id=detection.frame_id,
                            inference_latency_ms=detection.inference_latency_ms,
                            provider_name=detection.provider_name,
                            model_version=detection.model_version,
                        )
                    updated_persons.append(detection)
                person_detections = tuple(updated_persons)
            except Exception:
                pass

        provider_tracks = inference_res.tracked_objects
        tracks: tuple[TrackedObjectState, ...] = ()
        if provider_tracks:
            tracks = _provider_tracks_for_detections(
                provider_tracks,
                person_detections,
                allowed_classes=frozenset({"person"}),
            )
            tracks = suppress_duplicate_tracks(tracks, people_config.tracker)
        elif session.tracker:
            tracks = session.tracker.update(person_detections, timestamp)
            tracks = suppress_duplicate_tracks(tracks, people_config.tracker)

        people_snapshot = session.people_counter.update(
            camera_id=session.camera_id,
            tracks=tracks,
            zones=camera_zones,
            config=people_config,
            timestamp=timestamp,
        )
        session.last_people_snapshot = people_snapshot
        session.last_people_tracks = tracks
        line_events = session.people_counter.crossing_events(people_snapshot)

        vehicle_tracks: tuple[TrackedObjectState, ...] = ()
        if provider_tracks:
            vehicle_tracks = _provider_tracks_for_detections(
                provider_tracks,
                vehicle_detections,
                allowed_classes=vehicle_config.detection.allowed_classes,
            )
            vehicle_tracks = suppress_duplicate_vehicle_tracks(
                vehicle_tracks,
                vehicle_config.tracker,
            )
        elif session.vehicle_tracker:
            vehicle_tracks = session.vehicle_tracker.update(vehicle_detections, timestamp)
            vehicle_tracks = suppress_duplicate_vehicle_tracks(
                vehicle_tracks,
                vehicle_config.tracker,
            )
        vehicle_snapshot = session.vehicle_counter.update(
            camera_id=session.camera_id,
            tracks=vehicle_tracks,
            zones=camera_zones,
            config=vehicle_config,
            timestamp=timestamp,
        )
        session.last_vehicle_snapshot = vehicle_snapshot
        session.last_vehicle_tracks = vehicle_tracks

        if session.object_tracker is not None:
            object_tracks = (
                _provider_tracks_for_detections(
                    provider_tracks,
                    object_detections,
                    allowed_classes=multiclass_config.detection.enabled_classes,
                )
                if provider_tracks
                else session.object_tracker.update(object_detections, timestamp)
            )
            object_snapshot = self.object_counter.update(
                camera_id=session.camera_id,
                tracks=object_tracks,
                config=multiclass_config.counting,
                timestamp=timestamp,
            )
            session.last_object_tracks = object_tracks
            session.last_object_snapshot = object_snapshot

        rule_events = []
        if camera_zones:
            rule_events = self.zone_rule_engine.evaluate_rules(
                camera_id=session.camera_id,
                tracks=tracks,
                zones=camera_zones,
                timestamp=timestamp,
            )

        fall_events = []
        if pose_enabled and session.fall_state_machine:
            for track in tracks:
                if track.class_name == "person":
                    state = session.fall_state_machine.update_track(track, timestamp)
                    if state == "down":
                        from visionguard_edge.detection.contracts import ZoneEvent

                        evt_id = f"det:{session.camera_id}:global:fall:{int(timestamp)}"
                        zone_id = None
                        for zone in camera_zones:
                            from visionguard_edge.detection.rules import (
                                get_bottom_center,
                                is_point_in_polygon,
                            )

                            foot_point = get_bottom_center(track.bounding_box)
                            if is_point_in_polygon(foot_point, zone.normalized_polygon):
                                zone_id = uuid.UUID(zone.id)
                                break

                        fall_events.append(
                            ZoneEvent(
                                edge_event_id=evt_id,
                                camera_id=session.camera_id,
                                zone_id=zone_id,
                                event_type="fall",
                                confidence=track.confidence,
                                person_count=1,
                                occurred_at=timestamp,
                                detection_boxes=[
                                    track.bounding_box.to_detection_box(track.confidence)
                                ],
                            )
                        )

        fire_smoke_events = []
        if settings.fire_smoke_ai_enabled:
            fire_smoke_res = self.fire_smoke_detector.detect(packet)
            if session.fire_smoke_verifier:
                fire_smoke_events = session.fire_smoke_verifier.process_frame(
                    camera_id=session.camera_id,
                    detections=fire_smoke_res.detections,
                    timestamp=timestamp,
                )

        fight_events = []
        if settings.fight_ai_enabled and session.fight_fusion:
            fight_events = session.fight_fusion.update(
                camera_id=session.camera_id,
                tracks=tracks,
                timestamp=timestamp,
            )

        all_events = (
            list(rule_events)
            + list(line_events)
            + list(vehicle_snapshot.events)
            + list(fall_events)
            + list(fire_smoke_events)
            + list(fight_events)
        )
        for event in all_events:
            self._enqueue_ai_event(event, frame)

    def _enqueue_ai_event(self, event: ZoneEvent, frame: LocalFrame) -> None:
        if self.event_outbox.contains(event.edge_event_id):
            return
        occ = datetime.fromtimestamp(event.occurred_at, UTC)
        occurred_iso = occ.isoformat().replace("+00:00", "Z")
        metadata: dict[str, object] = {
            "simulated": False,
            "source": "edge_detector",
            "detection_boxes": event.detection_boxes,
        }
        if event.metadata:
            metadata.update(event.metadata)
        payload = {
            "edge_event_id": event.edge_event_id,
            "camera_id": str(event.camera_id),
            "zone_id": str(event.zone_id) if event.zone_id else None,
            "event_type": event.event_type,
            "confidence": float(event.confidence),
            "occurred_at": occurred_iso,
            "edge_detected_at": occurred_iso,
            "person_count": event.person_count,
            "metadata": metadata,
        }

        snapshot_path: Path | None = None
        try:
            snapshot_path = self.media_store.write_snapshot(
                edge_event_id=event.edge_event_id, frame=frame
            )
            self.event_outbox.enqueue(
                edge_event_id=event.edge_event_id,
                payload=payload,
                snapshot_path=str(snapshot_path),
            )
        except (ResourceLimitError, EventOutboxCapacityError, EventOutboxError, OSError):
            self.resource_drop_count += 1
            self.media_store.delete(snapshot_path)

    def _health(
        self,
        camera_id: uuid.UUID,
        status: str,
        error_code: str | None,
        *,
        observed_fps: float | None = None,
        people_snapshot: PeopleSnapshot | None = None,
        vehicle_snapshot: VehicleSnapshot | None = None,
        object_snapshot: MultiClassCountSnapshot | None = None,
        detector_version: str | None = None,
    ) -> dict[str, object]:
        safe_metadata: dict[str, object] = {"source": "edge_stream"}
        safe_metadata["detector_provider"] = self.detector_status.safe_metadata()
        if detector_version is not None:
            safe_metadata["person_model_version"] = detector_version
            safe_metadata["vehicle_model_version"] = detector_version
        if people_snapshot is not None:
            safe_metadata["visible_person_count"] = people_snapshot.visible_person_count
            safe_metadata["active_anonymous_track_count"] = (
                people_snapshot.active_anonymous_track_count
            )
            safe_metadata["entries"] = people_snapshot.entries
            safe_metadata["exits"] = people_snapshot.exits
            safe_metadata["estimated_occupancy"] = people_snapshot.estimated_occupancy
            safe_metadata["people_observed_at"] = people_snapshot.observed_at

        if vehicle_snapshot is not None:
            safe_metadata["vehicles_currently_visible"] = vehicle_snapshot.currently_visible
            safe_metadata["vehicle_active_anonymous_track_count"] = (
                vehicle_snapshot.active_anonymous_track_count
            )
            safe_metadata["vehicle_visible_by_class"] = vehicle_snapshot.visible_by_class
            safe_metadata["vehicle_counts_by_class_direction"] = (
                vehicle_snapshot.line_counts_by_class_direction
            )
            safe_metadata["estimated_parked_occupancy"] = (
                vehicle_snapshot.estimated_parked_occupancy
            )
            safe_metadata["vehicle_unique_local_tracks_by_class"] = (
                vehicle_snapshot.unique_local_tracks_by_class
            )
            safe_metadata["vehicle_observed_at"] = vehicle_snapshot.observed_at
            safe_metadata["vehicle_bucket_start"] = vehicle_snapshot.bucket_start
        if object_snapshot is not None:
            safe_metadata["object_visible_now_by_class"] = object_snapshot.visible_now
            safe_metadata["object_cumulative_unique_by_class"] = object_snapshot.cumulative_unique
            safe_metadata["object_entered_by_class"] = object_snapshot.entered
            safe_metadata["object_exited_by_class"] = object_snapshot.exited
            safe_metadata["object_zone_visible_now"] = object_snapshot.zone_visible_now
            safe_metadata["object_active_visit_count"] = object_snapshot.active_visit_count
            safe_metadata["object_counting_persistence"] = "memory_only_gate_17_1"
            safe_metadata["object_observed_at"] = object_snapshot.observed_at
        payload: dict[str, object] = {
            "report_id": str(uuid.uuid4()),
            "camera_id": str(camera_id),
            "status": status,
            "edge_observed_at": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
            "safe_metadata": safe_metadata,
        }
        if observed_fps is not None:
            payload["observed_fps"] = observed_fps
        if error_code is not None:
            payload["error_code"] = error_code
            payload["error_summary"] = error_code
        return payload


def _provider_tracks_for_detections(
    tracks: tuple[TrackedObjectState, ...],
    detections: tuple[Detection, ...],
    *,
    allowed_classes: Collection[str],
) -> tuple[TrackedObjectState, ...]:
    """Apply existing Vision OS filters without replacing provider-owned track identity."""

    accepted_ids = {
        detection.track_id for detection in detections if detection.track_id is not None
    }
    return tuple(
        track
        for track in tracks
        if track.class_name in allowed_classes and (track.is_lost or track.track_id in accepted_ids)
    )


def build_default_stream_manager(
    *,
    identity: DeviceIdentity,
    client: EdgeApiClient,
    config_cache: ConfigCacheStore,
    credential_store: CameraCredentialStore,
    ffmpeg_path: str,
    ffprobe_path: str,
    probe_timeout_seconds: float,
    read_timeout_seconds: float,
    sample_fps: float,
    max_streams: int,
    backoff_base_seconds: float,
    backoff_max_seconds: float,
    event_outbox: EventOutbox | None = None,
    media_store: BoundedMediaStore | None = None,
) -> CameraStreamManager:
    return CameraStreamManager(
        identity=identity,
        client=client,
        config_cache=config_cache,
        credential_store=credential_store,
        reader_factory=lambda: FFmpegStreamReader(
            ffmpeg_path=ffmpeg_path,
            ffprobe_path=ffprobe_path,
            probe_timeout_seconds=probe_timeout_seconds,
            read_timeout_seconds=read_timeout_seconds,
            sample_fps=sample_fps,
        ),
        max_streams=max_streams,
        backoff_base_seconds=backoff_base_seconds,
        backoff_max_seconds=backoff_max_seconds,
        event_outbox=event_outbox,
        media_store=media_store,
    )
