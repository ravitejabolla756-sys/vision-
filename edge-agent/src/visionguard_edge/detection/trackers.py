"""
ByteTrack-compatible tracker implementation.
"""

from __future__ import annotations

import uuid

import numpy as np

from visionguard_edge.detection.contracts import (
    BoundingBox,
    Detection,
    MultiObjectTracker,
    TrackedObjectState,
)


class STrack:
    """Single track state."""

    def __init__(
        self,
        tlbr: tuple[float, float, float, float],
        score: float,
        class_id: int,
        class_name: str,
        timestamp: float,
        track_id: int,
        keypoints: tuple[tuple[float, float, float], ...] | None = None,
        original_model_class: str | None = None,
        *,
        minimum_confirmed_hits: int = 1,
        class_lock_hits: int = 3,
        centroid_history_size: int = 32,
    ) -> None:
        self.tlbr = np.array(tlbr)
        self.score = score
        self.class_id = class_id
        self.class_name = class_name
        self.original_model_class = original_model_class or class_name
        self.track_id = track_id
        self.keypoints = keypoints
        self.minimum_confirmed_hits = minimum_confirmed_hits
        self.class_lock_hits = class_lock_hits
        self.centroid_history_size = centroid_history_size
        self.hit_count = 1
        self.class_votes: dict[str, int] = {class_name: 1}
        self.class_locked = class_lock_hits <= 1
        self.centroid_history: list[tuple[float, float]] = [self._centroid()]

        self.is_activated = False
        self.state = 1  # 1: Tracked, 2: Lost, 3: LongLost

        self.first_seen = timestamp
        self.last_seen = timestamp
        self.lost_count = 0

    @property
    def is_lost(self) -> bool:
        return self.state == 2

    def mark_lost(self) -> None:
        self.state = 2

    def mark_tracked(self, new_track: STrack, timestamp: float) -> None:
        self.tlbr = new_track.tlbr
        self.score = new_track.score
        self.hit_count += 1
        self.class_votes[new_track.class_name] = self.class_votes.get(new_track.class_name, 0) + 1
        if not self.class_locked:
            self.class_name = max(
                self.class_votes,
                key=lambda item: (self.class_votes[item], item == self.class_name),
            )
            if self.hit_count >= self.class_lock_hits:
                self.class_locked = True
        self.original_model_class = new_track.original_model_class
        self.last_seen = timestamp
        self.state = 1
        self.is_activated = True
        self.lost_count = 0
        self.keypoints = new_track.keypoints
        self.centroid_history.append(self._centroid())
        if len(self.centroid_history) > self.centroid_history_size:
            del self.centroid_history[: -self.centroid_history_size]

    @property
    def confirmed(self) -> bool:
        return self.hit_count >= self.minimum_confirmed_hits

    def compatible_with(self, other: STrack) -> bool:
        return _class_group(self.class_name) == _class_group(other.class_name)

    def _centroid(self) -> tuple[float, float]:
        return (
            float((self.tlbr[0] + self.tlbr[2]) / 2.0),
            float((self.tlbr[1] + self.tlbr[3]) / 2.0),
        )

    def predict(self) -> None:
        pass


class ByteTrackTracker(MultiObjectTracker):
    """
    ByteTrack-compatible multi-object tracker.
    Uses confidence thresholds and IOU association.
    """

    def __init__(
        self,
        track_thresh: float = 0.5,
        match_thresh: float = 0.8,
        max_lost_frames: int = 30,
        camera_id: uuid.UUID | None = None,
        minimum_confirmed_hits: int = 1,
        class_lock_hits: int = 3,
        centroid_history_size: int = 32,
    ) -> None:
        if minimum_confirmed_hits < 1:
            raise ValueError("Tracker confirmation hits must be positive.")
        if class_lock_hits < 1 or centroid_history_size < 1:
            raise ValueError("Tracker class-lock and history limits must be positive.")
        self.track_thresh = track_thresh
        self.match_thresh = match_thresh
        self.max_lost_frames = max_lost_frames
        self.camera_id = camera_id
        self.minimum_confirmed_hits = minimum_confirmed_hits
        self.class_lock_hits = class_lock_hits
        self.centroid_history_size = centroid_history_size

        self.tracked_stracks: list[STrack] = []
        self.lost_stracks: list[STrack] = []
        self._next_id = 1

    def reset(self, *, preserve_id_sequence: bool = False) -> None:
        self.tracked_stracks.clear()
        self.lost_stracks.clear()
        if not preserve_id_sequence:
            self._next_id = 1

    def update(
        self, detections: tuple[Detection, ...], timestamp: float
    ) -> tuple[TrackedObjectState, ...]:
        """Update tracker with new detections."""
        activated_stracks = []
        lost_stracks = []

        # Step 1: Filter high and low detections
        detections_high: list[STrack] = []
        detections_low: list[STrack] = []

        for det in detections:
            box = det.bounding_box
            tlbr = (box.x1, box.y1, box.x2, box.y2)
            strack = STrack(
                tlbr,
                det.confidence,
                det.class_id,
                det.class_name,
                timestamp,
                -1,
                keypoints=det.keypoints,
                original_model_class=det.original_model_class,
                minimum_confirmed_hits=self.minimum_confirmed_hits,
                class_lock_hits=self.class_lock_hits,
                centroid_history_size=self.centroid_history_size,
            )

            if det.confidence >= self.track_thresh:
                detections_high.append(strack)
            else:
                detections_low.append(strack)

        # Predict current active/lost tracks
        for t in self.tracked_stracks:
            t.predict()
        for t in self.lost_stracks:
            t.predict()

        # Step 2: First association (High detections with Active tracks)
        dists = self._iou_distance(self.tracked_stracks, detections_high)
        matches, u_track_idx, u_detection_high_idx = self._linear_assignment(
            dists, self.match_thresh
        )

        for itr, idet in matches:
            track = self.tracked_stracks[itr]
            det_high = detections_high[idet]
            track.mark_tracked(det_high, timestamp)
            activated_stracks.append(track)

        # Step 2.5: Associate unmatched high detections with lost tracks to refind them
        unmatched_high_dets = [detections_high[i] for i in u_detection_high_idx]
        dists_lost = self._iou_distance(self.lost_stracks, unmatched_high_dets)
        matches_lost, u_lost_idx, u_high_lost_idx = self._linear_assignment(
            dists_lost, self.match_thresh
        )

        for ilost, idet in matches_lost:
            track = self.lost_stracks[ilost]
            det_high = unmatched_high_dets[idet]
            track.mark_tracked(det_high, timestamp)
            activated_stracks.append(track)

        # Step 3: Second association (Low detections with unassociated tracks)
        unassociated_tracks = [
            self.tracked_stracks[i] for i in u_track_idx if self.tracked_stracks[i].state == 1
        ]
        dists_low = self._iou_distance(unassociated_tracks, detections_low)
        matches_second, u_track_idx_second, _ = self._linear_assignment(dists_low, 0.5)

        for itr, idet in matches_second:
            track = unassociated_tracks[itr]
            det_low = detections_low[idet]
            track.mark_tracked(det_low, timestamp)
            activated_stracks.append(track)

        # For remaining unassociated tracks, mark them as lost
        for i in u_track_idx_second:
            track = unassociated_tracks[i]
            if not track.is_lost:
                track.mark_lost()
                lost_stracks.append(track)

        # Step 4: Deal with unassociated high detections that weren't matched
        # to active or lost (initiate new tracks)
        unassociated_high_detections = [unmatched_high_dets[i] for i in u_high_lost_idx]
        for det_new in unassociated_high_detections:
            det_new.track_id = self._next_id
            self._next_id += 1
            det_new.state = 1
            det_new.is_activated = True
            activated_stracks.append(det_new)

        # Update active and lost lists
        new_tracked: list[STrack] = []
        for t in self.tracked_stracks:
            if t.state == 1:
                new_tracked.append(t)

        for t in activated_stracks:
            if t not in new_tracked:
                new_tracked.append(t)

        self.tracked_stracks = new_tracked

        # Merge new lost tracks
        for t in lost_stracks:
            if t not in self.lost_stracks:
                self.lost_stracks.append(t)

        active_lost = []
        for t in self.lost_stracks:
            if t.state == 2:
                t.lost_count += 1
                if t.lost_count <= self.max_lost_frames:
                    active_lost.append(t)
        self.lost_stracks = active_lost

        # Clean tracked list of any stray lost states
        self.tracked_stracks = [t for t in self.tracked_stracks if t.state == 1]

        # Step 5: Output all currently active and lost tracks
        states = []
        for t in self.tracked_stracks + self.lost_stracks:
            bbox = BoundingBox(t.tlbr[0], t.tlbr[1], t.tlbr[2], t.tlbr[3])
            states.append(
                TrackedObjectState(
                    track_id=t.track_id,
                    bounding_box=bbox,
                    confidence=t.score,
                    class_id=t.class_id,
                    class_name=t.class_name,
                    is_lost=t.is_lost,
                    first_seen=t.first_seen,
                    last_seen=t.last_seen,
                    keypoints=t.keypoints,
                    camera_id=self.camera_id,
                    original_model_class=t.original_model_class,
                    centroid_history=tuple(t.centroid_history),
                    confirmed=t.confirmed,
                    missing_frame_count=t.lost_count,
                )
            )
        return tuple(states)

    def _iou_distance(self, tracks: list[STrack], detections: list[STrack]) -> np.ndarray:
        if not tracks or not detections:
            return np.empty((len(tracks), len(detections)))

        dists = np.zeros((len(tracks), len(detections)), dtype=np.float32)
        for i, track in enumerate(tracks):
            for j, det in enumerate(detections):
                if not track.compatible_with(det):
                    dists[i, j] = 1.0
                    continue
                t_box = track.tlbr
                d_box = det.tlbr

                x1 = max(t_box[0], d_box[0])
                y1 = max(t_box[1], d_box[1])
                x2 = min(t_box[2], d_box[2])
                y2 = min(t_box[3], d_box[3])

                intersection = max(0.0, x2 - x1) * max(0.0, y2 - y1)
                area_t = (t_box[2] - t_box[0]) * (t_box[3] - t_box[1])
                area_d = (d_box[2] - d_box[0]) * (d_box[3] - d_box[1])
                union = area_t + area_d - intersection

                iou = intersection / union if union > 0 else 0.0
                dists[i, j] = 1.0 - iou
        return dists

    def _linear_assignment(
        self, dists: np.ndarray, threshold: float
    ) -> tuple[list[tuple[int, int]], list[int], list[int]]:
        """Greedy matching implementation of linear assignment to avoid external dependencies."""
        if dists.size == 0:
            return [], list(range(dists.shape[0])), list(range(dists.shape[1]))

        matches = []
        num_rows, num_cols = dists.shape
        matched_rows = set()
        matched_cols = set()

        flat_indices = np.argsort(dists, axis=None)
        for idx in flat_indices:
            r = idx // num_cols
            c = idx % num_cols

            if r in matched_rows or c in matched_cols:
                continue

            if dists[r, c] > threshold:
                break

            matches.append((r, c))
            matched_rows.add(r)
            matched_cols.add(c)

        unmatched_rows = [r for r in range(num_rows) if r not in matched_rows]
        unmatched_cols = [c for c in range(num_cols) if c not in matched_cols]

        return matches, unmatched_rows, unmatched_cols


class FakeTracker(MultiObjectTracker):
    """
    Deterministic fake tracker for testing.
    Assigns track IDs in sequence based on detection input order.
    """

    def __init__(self) -> None:
        self._next_id = 1

    def reset(self) -> None:
        self._next_id = 1

    def update(
        self, detections: tuple[Detection, ...], timestamp: float
    ) -> tuple[TrackedObjectState, ...]:
        states = []
        for det in detections:
            track_id = self._next_id
            self._next_id += 1
            states.append(
                TrackedObjectState(
                    track_id=track_id,
                    bounding_box=det.bounding_box,
                    confidence=det.confidence,
                    class_id=det.class_id,
                    class_name=det.class_name,
                    is_lost=False,
                    first_seen=timestamp,
                    last_seen=timestamp,
                    keypoints=det.keypoints,
                    original_model_class=det.original_model_class,
                    centroid_history=(
                        (
                            (det.bounding_box.x1 + det.bounding_box.x2) / 2.0,
                            (det.bounding_box.y1 + det.bounding_box.y2) / 2.0,
                        ),
                    ),
                )
            )
        return tuple(states)


def _class_group(class_name: str) -> str:
    if class_name == "person":
        return "person"
    if class_name in {"car", "bus", "van", "truck", "motorcycle", "bicycle"}:
        return "vehicle"
    return class_name
