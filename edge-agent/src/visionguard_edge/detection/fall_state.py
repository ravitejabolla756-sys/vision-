"""
Temporal Fall State Machine.
Tracks person height ratios, torso orientations, vertical velocities, and persistence.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from visionguard_edge.detection.contracts import TrackedObjectState


@dataclass
class FallTrackState:
    """Historical signals for a specific track to evaluate temporal drops."""

    track_id: int
    state: str = "normal"  # "normal", "possible_fall", "falling", "down", "recovered"
    last_timestamp: float = 0.0
    first_seen_down: float | None = None

    # Historical heights and widths for vertical velocity and aspect ratios
    history: list[tuple[float, float, float]] = field(
        default_factory=list
    )  # (timestamp, height, width)


class FallStateMachine:
    """
    Temporal State Machine for detecting falls.
    Avoids false triggers on single frames by checking aspect ratios, orientational drop,
    vertical drop velocities, and loitering horizontal/low persistence.
    """

    def __init__(
        self,
        fall_velocity_threshold: float = 0.15,  # vertical height reduction rate per second
        aspect_ratio_threshold: float = 1.3,  # w/h ratio to indicate lying down
        persistence_duration_seconds: float = 2.0,  # stay down before final fall alert
        min_keypoint_confidence: float = 0.4,  # pose joint filter
    ) -> None:
        self.fall_velocity_threshold = fall_velocity_threshold
        self.aspect_ratio_threshold = aspect_ratio_threshold
        self.persistence_duration_seconds = persistence_duration_seconds
        self.min_keypoint_confidence = min_keypoint_confidence

        self.tracks: dict[int, FallTrackState] = {}

    def reset(self) -> None:
        self.tracks.clear()

    def update_track(self, track: TrackedObjectState, timestamp: float) -> str:
        """
        Update the state machine with a track's new location and pose keypoints.
        Returns the updated state string: "normal", "possible_fall", "falling", "down", "recovered".
        """
        if track.track_id not in self.tracks:
            self.tracks[track.track_id] = FallTrackState(
                track_id=track.track_id, last_timestamp=timestamp
            )

        t_state = self.tracks[track.track_id]

        box = track.bounding_box
        w = box.x2 - box.x1
        h = box.y2 - box.y1
        aspect_ratio = w / h if h > 0 else 0.0

        # Compute vertical velocity if history exists
        vert_velocity = 0.0
        if t_state.history:
            prev_time, prev_h, _ = t_state.history[-1]
            time_diff = timestamp - prev_time
            if time_diff > 0:
                # Vertical height drop velocity (reduction in box height over time)
                # Larger value means rapid flattening/vertical collapse
                vert_velocity = (prev_h - h) / time_diff

        # Append to history, keeping last 10 frames
        t_state.history.append((timestamp, h, w))
        if len(t_state.history) > 10:
            t_state.history.pop(0)

        # Look at keypoints torso orientation (shoulders vs hips) if available
        # COCO Pose Keypoints index:
        # 5: L_Shoulder, 6: R_Shoulder, 11: L_Hip, 12: R_Hip
        is_horizontal = False
        if track.keypoints and len(track.keypoints) >= 13:
            l_sh = track.keypoints[5]
            r_sh = track.keypoints[6]
            l_hip = track.keypoints[11]
            r_hip = track.keypoints[12]

            # Check confidences
            if (
                l_sh[2] >= self.min_keypoint_confidence
                and r_sh[2] >= self.min_keypoint_confidence
                and l_hip[2] >= self.min_keypoint_confidence
                and r_hip[2] >= self.min_keypoint_confidence
            ):
                # Center point of shoulders and hips
                shoulder_y = (l_sh[1] + r_sh[1]) / 2.0
                shoulder_x = (l_sh[0] + r_sh[0]) / 2.0
                hip_y = (l_hip[1] + r_hip[1]) / 2.0
                hip_x = (l_hip[0] + r_hip[0]) / 2.0

                dx = hip_x - shoulder_x
                dy = hip_y - shoulder_y

                # Compute angle relative to vertical axis
                angle_rad = math.atan2(abs(dx), abs(dy)) if dy != 0 else math.pi / 2
                angle_deg = math.degrees(angle_rad)

                # Angle > 45 degrees indicates horizontal torso layout
                if angle_deg > 45.0:
                    is_horizontal = True

        # State Transitions
        if t_state.state == "normal":
            if vert_velocity >= self.fall_velocity_threshold:
                t_state.state = "possible_fall"
            elif aspect_ratio >= self.aspect_ratio_threshold or is_horizontal:
                # Gradual fall or sitting/lying down directly
                t_state.state = "possible_fall"

        elif t_state.state == "possible_fall":
            # If aspect ratio is lying down or torso is horizontal, transitioning into falling/down
            if aspect_ratio >= self.aspect_ratio_threshold or is_horizontal:
                t_state.state = "falling"
                t_state.first_seen_down = timestamp
            else:
                # Recovery check
                t_state.state = "normal"

        elif t_state.state == "falling":
            # Check if persistence period is satisfied
            if aspect_ratio >= self.aspect_ratio_threshold or is_horizontal:
                first_down = t_state.first_seen_down or timestamp
                if timestamp - first_down >= self.persistence_duration_seconds:
                    t_state.state = "down"
            else:
                # Recovered
                t_state.state = "recovered"
                t_state.first_seen_down = None

        elif t_state.state in ("down", "recovered"):
            # Check for recovery back to normal
            if aspect_ratio < (self.aspect_ratio_threshold * 0.8) and not is_horizontal:
                t_state.state = "normal"
                t_state.first_seen_down = None
            elif t_state.state == "recovered":
                # Toggle recovered back to normal once confirmed
                t_state.state = "normal"

        t_state.last_timestamp = timestamp
        return t_state.state
