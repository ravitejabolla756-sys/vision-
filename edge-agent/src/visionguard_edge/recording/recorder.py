from __future__ import annotations

import hashlib
import json
import os
import subprocess
import threading
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

from visionguard_edge.credentials import CameraCredentialSecret
from visionguard_edge.recording.catalog import RecordingCatalogue
from visionguard_edge.recording.models import (
    CameraRecordingSpec,
    SegmentProbe,
    SegmentState,
    ValidationState,
)
from visionguard_edge.recording.storage import (
    make_parent,
    prepare_recording_root,
    restrict_file,
    safe_path,
)
from visionguard_edge.rtsp import build_rtsp_url


class RecordingError(RuntimeError):
    code = "recording_failed"


class StreamRecordingError(RecordingError):
    code = "stream_unavailable"


class SegmentValidationError(RecordingError):
    code = "segment_validation_failed"


class UnsupportedRecordingFormatError(RecordingError):
    code = "unsupported_recording_format"


class FFmpegSegmentRecorder:
    """Creates one bounded Matroska segment by source-stream remuxing."""

    def __init__(
        self,
        *,
        root: Path,
        catalogue: RecordingCatalogue,
        ffmpeg_path: str,
        ffprobe_path: str,
        shutdown_timeout_seconds: float,
    ) -> None:
        self.root = prepare_recording_root(root)
        self.catalogue = catalogue
        self.ffmpeg_path = ffmpeg_path
        self.ffprobe_path = ffprobe_path
        self.shutdown_timeout_seconds = shutdown_timeout_seconds

    def record_one(
        self,
        *,
        spec: CameraRecordingSpec,
        credential: CameraCredentialSecret,
        stop_event: threading.Event,
    ) -> str:
        segment_id = str(uuid.uuid4())
        started_at = datetime.now(UTC)
        relative = self._relative_locator(spec.camera_id, started_at, segment_id)
        final_path = safe_path(self.root, relative)
        temporary_path = final_path.with_suffix(f"{final_path.suffix}.part")
        make_parent(final_path)
        self.catalogue.begin_segment(
            segment_id=segment_id,
            spec=spec,
            started_at=started_at,
            planned_end_at=started_at + timedelta(seconds=spec.segment_duration_seconds),
            relative_locator=relative,
            retention_expires_at=started_at + timedelta(days=spec.retention_days),
        )

        command = self._command(
            credential=credential,
            output=temporary_path,
            duration_seconds=spec.segment_duration_seconds,
            record_audio=spec.record_audio,
        )
        process: subprocess.Popen[bytes] | None = None
        try:
            process = subprocess.Popen(
                command,
                stdin=subprocess.PIPE,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
                shell=False,
            )
            self._wait_for_process(process, stop_event)
            stderr = b"" if process.stderr is None else process.stderr.read(8192)
            if process.returncode != 0:
                raise StreamRecordingError(self._failure_code(stderr))
            probe = self.probe(temporary_path)
            checksum = self.checksum(temporary_path)
            size = temporary_path.stat().st_size
            if size <= 0:
                raise SegmentValidationError("empty_segment")
            os.replace(temporary_path, final_path)
            restrict_file(final_path)
            ended_at = started_at + timedelta(seconds=probe.duration_seconds)
            self.catalogue.finalize_segment(
                segment_id=segment_id,
                ended_at=ended_at,
                probe=probe,
                byte_size=size,
                checksum_sha256=checksum,
            )
            return segment_id
        except (OSError, subprocess.SubprocessError) as exc:
            self.catalogue.mark_segment(
                segment_id,
                state=SegmentState.FAILED,
                validation=ValidationState.FAILED,
                reason="recorder_process_failed",
            )
            self._remove_disposable(temporary_path)
            raise StreamRecordingError("recorder_process_failed") from exc
        except RecordingError:
            state = SegmentState.CORRUPT if temporary_path.exists() else SegmentState.FAILED
            self.catalogue.mark_segment(
                segment_id,
                state=state,
                validation=ValidationState.FAILED,
                reason="segment_finalization_failed",
            )
            quarantine_locator = self.quarantine(temporary_path, spec.camera_id, segment_id)
            if quarantine_locator is not None:
                self.catalogue.relocate(segment_id, quarantine_locator)
            raise
        finally:
            if process is not None and process.poll() is None:
                process.kill()
                process.wait(timeout=self.shutdown_timeout_seconds)

    def probe(self, path: Path) -> SegmentProbe:
        command = [
            self.ffprobe_path,
            "-v",
            "error",
            "-show_entries",
            "stream=codec_name,codec_type,width,height:format=format_name,duration",
            "-of",
            "json",
            str(path),
        ]
        try:
            completed = subprocess.run(
                command,
                check=False,
                capture_output=True,
                shell=False,
                timeout=30,
            )
        except (OSError, subprocess.SubprocessError) as exc:
            raise SegmentValidationError("ffprobe_unavailable") from exc
        if completed.returncode != 0:
            raise SegmentValidationError("ffprobe_rejected_segment")
        try:
            payload = json.loads(completed.stdout)
            streams = payload["streams"]
            video = next(item for item in streams if item.get("codec_type") == "video")
            format_data = payload["format"]
            duration = float(format_data["duration"])
            formats = set(str(format_data["format_name"]).split(","))
            container = "mp4"
            codec = str(video["codec_name"])
            width = int(video["width"])
            height = int(video["height"])
        except (KeyError, TypeError, ValueError, StopIteration) as exc:
            raise SegmentValidationError("ffprobe_metadata_incomplete") from exc
        if "mp4" not in formats:
            raise UnsupportedRecordingFormatError("container_not_mp4")
        if duration <= 0 or width <= 0 or height <= 0 or not codec:
            raise SegmentValidationError("ffprobe_metadata_invalid")
        return SegmentProbe(
            duration_seconds=duration,
            codec=codec,
            container=container,
            width=width,
            height=height,
        )

    @staticmethod
    def checksum(path: Path) -> str:
        digest = hashlib.sha256()
        with path.open("rb") as handle:
            for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(chunk)
        return digest.hexdigest()

    def _command(
        self,
        *,
        credential: CameraCredentialSecret,
        output: Path,
        duration_seconds: int,
        record_audio: bool,
    ) -> list[str]:
        command = [
            self.ffmpeg_path,
            "-hide_banner",
            "-loglevel",
            "error",
            "-nostats",
            "-rtsp_transport",
            credential.transport,
            "-i",
            build_rtsp_url(credential),
            "-map",
            "0:v:0",
        ]
        if record_audio:
            command.extend(["-map", "0:a?"])
        else:
            command.append("-an")
        command.extend(
            [
                "-c",
                "copy",
                "-t",
                str(duration_seconds),
                "-f",
                "mp4",
                "-y",
                str(output),
            ]
        )
        return command

    def _wait_for_process(
        self,
        process: subprocess.Popen[bytes],
        stop_event: threading.Event,
    ) -> None:
        while process.poll() is None:
            if stop_event.wait(0.1):
                if process.stdin is not None:
                    try:
                        process.stdin.write(b"q\n")
                        process.stdin.flush()
                    except OSError:
                        pass
                try:
                    process.wait(timeout=self.shutdown_timeout_seconds)
                except subprocess.TimeoutExpired:
                    process.terminate()
                    process.wait(timeout=self.shutdown_timeout_seconds)
                return
        process.wait()

    def quarantine(
        self,
        path: Path,
        camera_id: uuid.UUID,
        segment_id: str,
    ) -> str | None:
        if not path.exists():
            return None
        relative = f"quarantine/{camera_id}/{segment_id}.mp4.quarantine"
        quarantine = safe_path(self.root, relative)
        make_parent(quarantine)
        try:
            os.replace(path, quarantine)
            restrict_file(quarantine)
        except OSError:
            self._remove_disposable(path)
            return None
        return relative

    @staticmethod
    def _relative_locator(
        camera_id: uuid.UUID,
        started_at: datetime,
        segment_id: str,
    ) -> str:
        return f"{camera_id}/{started_at:%Y/%m/%d}/{segment_id}.mp4"

    @staticmethod
    def _failure_code(stderr: bytes) -> str:
        normalized = stderr.decode("utf-8", errors="ignore").lower()
        if "codec" in normalized and ("not supported" in normalized or "unsupported" in normalized):
            return "unsupported_codec"
        if "space" in normalized or "no space left" in normalized:
            return "out_of_space"
        return "stream_unavailable"

    @staticmethod
    def _remove_disposable(path: Path) -> None:
        try:
            path.unlink(missing_ok=True)
        except OSError:
            pass
