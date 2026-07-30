"""Edge-local rolling recording and safe segment catalogue."""

from visionguard_edge.recording.catalog import RecordingCatalogue
from visionguard_edge.recording.models import (
    CameraRecordingSpec,
    GapReason,
    RecordingConfig,
    SegmentRecord,
    SegmentState,
)
from visionguard_edge.recording.recorder import FFmpegSegmentRecorder
from visionguard_edge.recording.supervisor import RecordingSupervisor

__all__ = [
    "CameraRecordingSpec",
    "FFmpegSegmentRecorder",
    "GapReason",
    "RecordingCatalogue",
    "RecordingConfig",
    "RecordingSupervisor",
    "SegmentRecord",
    "SegmentState",
]
