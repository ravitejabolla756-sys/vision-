from __future__ import annotations

import uuid
from dataclasses import dataclass, field

from visionguard_edge.detection.contracts import BoundingBox, TrackedObjectState


@dataclass(frozen=True, slots=True)
class NvDCFTrackMetadata:
    track_id: int
    class_id: int
    original_model_class: str
    canonical_class: str
    confidence: float
    bounding_box: BoundingBox
    track_age_frames: int
    confirmed: bool
    first_seen: float | None = None
    last_seen: float | None = None

    def __post_init__(self) -> None:
        if self.track_id < 0 or self.track_age_frames < 0:
            raise ValueError("NvDCF track identifiers and ages cannot be negative.")
        if not 0.0 <= self.confidence <= 1.0:
            raise ValueError("NvDCF track confidence must be normalized.")
        if not self.original_model_class.strip() or not self.canonical_class.strip():
            raise ValueError("NvDCF track classes cannot be empty.")
        if not self.bounding_box.is_normalized:
            raise ValueError("NvDCF track boxes must use normalized coordinates.")


@dataclass(slots=True)
class _TrackState:
    track_id: int
    class_id: int
    original_model_class: str
    class_name: str
    confidence: float
    bounding_box: BoundingBox
    first_seen: float
    last_seen: float
    hit_count: int
    confirmed: bool
    class_votes: dict[str, int] = field(default_factory=dict)
    centroid_history: list[tuple[float, float]] = field(default_factory=list)
    missing_frame_count: int = 0


@dataclass(slots=True)
class _CameraState:
    tracks: dict[int, _TrackState] = field(default_factory=dict)
    last_frame_id: int = -1
    last_output: tuple[TrackedObjectState, ...] = ()


class NvDCFTrackingAdapter:
    """Converts local DeepStream NvDCF metadata into Vision OS track state."""

    def __init__(
        self,
        *,
        lost_track_timeout_seconds: float = 2.0,
        confirmation_hits: int = 2,
        class_lock_hits: int = 3,
        centroid_history_size: int = 32,
    ) -> None:
        if lost_track_timeout_seconds < 0:
            raise ValueError("NvDCF lost-track timeout cannot be negative.")
        if confirmation_hits < 1 or class_lock_hits < 1 or centroid_history_size < 1:
            raise ValueError("NvDCF confirmation, class-lock, and history limits must be positive.")
        self.lost_track_timeout_seconds = lost_track_timeout_seconds
        self.confirmation_hits = confirmation_hits
        self.class_lock_hits = class_lock_hits
        self.centroid_history_size = centroid_history_size
        self._cameras: dict[uuid.UUID, _CameraState] = {}

    def reset_camera(self, camera_id: uuid.UUID) -> None:
        self._cameras.pop(camera_id, None)

    def reset(self) -> None:
        self._cameras.clear()

    def update(
        self,
        *,
        camera_id: uuid.UUID,
        frame_id: int,
        captured_at: float,
        tracks: tuple[NvDCFTrackMetadata, ...],
    ) -> tuple[TrackedObjectState, ...]:
        camera = self._cameras.setdefault(camera_id, _CameraState())
        if frame_id < camera.last_frame_id:
            raise ValueError("NvDCF metadata arrived out of order.")
        if frame_id == camera.last_frame_id:
            return camera.last_output
        if len({item.track_id for item in tracks}) != len(tracks):
            raise ValueError("NvDCF metadata contains duplicate track identifiers.")

        observed_ids: set[int] = set()
        for item in tracks:
            observed_ids.add(item.track_id)
            state = camera.tracks.get(item.track_id)
            if state is None:
                first_seen = item.first_seen if item.first_seen is not None else captured_at
                state = _TrackState(
                    track_id=item.track_id,
                    class_id=item.class_id,
                    original_model_class=item.original_model_class,
                    class_name=item.canonical_class,
                    confidence=item.confidence,
                    bounding_box=item.bounding_box,
                    first_seen=first_seen,
                    last_seen=item.last_seen if item.last_seen is not None else captured_at,
                    hit_count=max(1, item.track_age_frames),
                    confirmed=item.confirmed,
                    class_votes={item.canonical_class: 1},
                    centroid_history=[_centroid(item.bounding_box)],
                )
                camera.tracks[item.track_id] = state
            else:
                existing_state = state
                existing_state.class_votes[item.canonical_class] = (
                    existing_state.class_votes.get(item.canonical_class, 0) + 1
                )
                existing_state.hit_count = max(existing_state.hit_count + 1, item.track_age_frames)
                if existing_state.hit_count < self.class_lock_hits:
                    existing_state.class_name = max(
                        existing_state.class_votes,
                        key=lambda class_name: (
                            existing_state.class_votes[class_name],
                            class_name == existing_state.class_name,
                        ),
                    )
                existing_state.class_id = item.class_id
                existing_state.original_model_class = item.original_model_class
                existing_state.confidence = item.confidence
                existing_state.bounding_box = item.bounding_box
                existing_state.last_seen = (
                    item.last_seen if item.last_seen is not None else captured_at
                )
                existing_state.confirmed = item.confirmed
                existing_state.missing_frame_count = 0
                existing_state.centroid_history.append(_centroid(item.bounding_box))
                if len(existing_state.centroid_history) > self.centroid_history_size:
                    del existing_state.centroid_history[: -self.centroid_history_size]

        output: list[TrackedObjectState] = []
        for track_id, state in list(camera.tracks.items()):
            is_lost = track_id not in observed_ids
            if is_lost:
                state.missing_frame_count += 1
                if captured_at - state.last_seen > self.lost_track_timeout_seconds:
                    camera.tracks.pop(track_id, None)
                    continue
            output.append(
                TrackedObjectState(
                    track_id=state.track_id,
                    bounding_box=state.bounding_box,
                    confidence=state.confidence,
                    class_id=state.class_id,
                    class_name=state.class_name,
                    is_lost=is_lost,
                    first_seen=state.first_seen,
                    last_seen=state.last_seen,
                    camera_id=camera_id,
                    original_model_class=state.original_model_class,
                    centroid_history=tuple(state.centroid_history),
                    confirmed=(state.confirmed and state.hit_count >= self.confirmation_hits),
                    missing_frame_count=state.missing_frame_count,
                )
            )

        camera.last_frame_id = frame_id
        camera.last_output = tuple(sorted(output, key=lambda item: item.track_id))
        return camera.last_output


def _centroid(box: BoundingBox) -> tuple[float, float]:
    return ((box.x1 + box.x2) / 2.0, (box.y1 + box.y2) / 2.0)
