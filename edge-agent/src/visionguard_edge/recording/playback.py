from __future__ import annotations

import hashlib
import json
import subprocess
from dataclasses import dataclass
from pathlib import Path

from visionguard_edge.recording.models import SegmentProbe
from visionguard_edge.recording.storage import prepare_recording_root, safe_path


class PlaybackPackagingError(RuntimeError):
    code = "playback_packaging_failed"


class MissingSourceSegmentError(PlaybackPackagingError):
    code = "source_unavailable"


class CorruptSourceSegmentError(PlaybackPackagingError):
    code = "source_checksum_failed"


class ExactCutUnsupportedError(PlaybackPackagingError):
    code = "EXACT_CUT_UNSUPPORTED"


@dataclass(frozen=True, slots=True)
class SourceSegment:
    edge_locator: str
    checksum_sha256: str
    started_at: str
    ended_at: str


@dataclass(frozen=True, slots=True)
class PreparedMedia:
    path: Path
    content_type: str
    size_bytes: int
    checksum_sha256: str
    probe: SegmentProbe


class EdgePlaybackPackager:
    def __init__(
        self,
        *,
        root: Path,
        work_root: Path,
        ffmpeg_path: str,
        ffprobe_path: str,
    ) -> None:
        self.root = prepare_recording_root(root)
        self.work_root = prepare_recording_root(work_root)
        self.ffmpeg_path = ffmpeg_path
        self.ffprobe_path = ffprobe_path

    def prepare_mp4(self, *, job_id: str, segments: list[SourceSegment]) -> PreparedMedia:
        if not segments:
            raise MissingSourceSegmentError("no_source_segments")
        sources = [self._verified_source(segment) for segment in segments]
        job_dir = self._job_dir(job_id)
        output = job_dir / f"{job_id}.mp4"
        concat_file = job_dir / "concat.txt"
        concat_file.write_text(
            "".join(f"file '{self._ffconcat_path(path)}'\n" for path in sources),
            encoding="utf-8",
        )
        command = [
            self.ffmpeg_path,
            "-hide_banner",
            "-loglevel",
            "error",
            "-nostats",
            "-f",
            "concat",
            "-safe",
            "0",
            "-i",
            str(concat_file),
            "-c",
            "copy",
            "-movflags",
            "+faststart",
            "-y",
            str(output),
        ]
        completed = subprocess.run(
            command, capture_output=True, check=False, shell=False, timeout=120
        )
        if completed.returncode != 0:
            raise PlaybackPackagingError("ffmpeg_concat_failed")
        return self._prepared(output, "video/mp4")

    def thumbnail(
        self, *, job_id: str, segment: SourceSegment, width: int, height: int
    ) -> PreparedMedia:
        source = self._verified_source(segment)
        job_dir = self._job_dir(job_id)
        output = job_dir / f"{job_id}.jpg"
        command = [
            self.ffmpeg_path,
            "-hide_banner",
            "-loglevel",
            "error",
            "-nostats",
            "-i",
            str(source),
            "-frames:v",
            "1",
            "-vf",
            f"scale={width}:{height}:force_original_aspect_ratio=decrease,pad={width}:{height}:(ow-iw)/2:(oh-ih)/2",
            "-y",
            str(output),
        ]
        completed = subprocess.run(
            command, capture_output=True, check=False, shell=False, timeout=60
        )
        if completed.returncode != 0:
            raise PlaybackPackagingError("ffmpeg_thumbnail_failed")
        return self._prepared(output, "image/jpeg")

    def cleanup_job(self, job_id: str) -> None:
        job_dir = self._job_dir(job_id)
        if not job_dir.exists():
            return
        for path in sorted(job_dir.rglob("*"), reverse=True):
            try:
                if path.is_file() or path.is_symlink():
                    path.unlink()
                elif path.is_dir():
                    path.rmdir()
            except OSError:
                pass
        try:
            job_dir.rmdir()
        except OSError:
            pass

    def _verified_source(self, segment: SourceSegment) -> Path:
        source = safe_path(self.root, segment.edge_locator)
        if not source.is_file():
            raise MissingSourceSegmentError("source_segment_missing")
        if source.is_symlink():
            raise MissingSourceSegmentError("source_segment_symlink")
        if self._checksum(source) != segment.checksum_sha256.lower():
            raise CorruptSourceSegmentError("source_checksum_mismatch")
        self._probe(source)
        return source

    def _prepared(self, path: Path, content_type: str) -> PreparedMedia:
        if not path.is_file() or path.stat().st_size <= 0:
            raise PlaybackPackagingError("empty_output")
        return PreparedMedia(
            path=path,
            content_type=content_type,
            size_bytes=path.stat().st_size,
            checksum_sha256=self._checksum(path),
            probe=self._probe(path)
            if content_type == "video/mp4"
            else SegmentProbe(0.001, "mjpeg", "image2", 1, 1),
        )

    def _probe(self, path: Path) -> SegmentProbe:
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
        completed = subprocess.run(
            command, capture_output=True, check=False, shell=False, timeout=30
        )
        if completed.returncode != 0:
            raise PlaybackPackagingError("ffprobe_failed")
        try:
            payload = json.loads(completed.stdout)
            video = next(item for item in payload["streams"] if item.get("codec_type") == "video")
            format_data = payload["format"]
            duration = float(format_data.get("duration") or 0)
            formats = set(str(format_data.get("format_name") or "").split(","))
            container = (
                "mp4" if "mp4" in formats else str(format_data.get("format_name") or "unknown")
            )
            codec = str(video["codec_name"])
            width = int(video["width"])
            height = int(video["height"])
        except (KeyError, TypeError, ValueError, StopIteration) as exc:
            raise PlaybackPackagingError("ffprobe_metadata_invalid") from exc
        if duration <= 0 or width <= 0 or height <= 0:
            raise PlaybackPackagingError("ffprobe_metadata_invalid")
        return SegmentProbe(duration, codec, container, width, height)

    @staticmethod
    def _checksum(path: Path) -> str:
        digest = hashlib.sha256()
        with path.open("rb") as handle:
            for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(chunk)
        return digest.hexdigest()

    def _job_dir(self, job_id: str) -> Path:
        if not job_id.replace("-", "").isalnum():
            raise PlaybackPackagingError("unsafe_job_id")
        job_dir = safe_path(self.work_root, job_id)
        job_dir.mkdir(parents=True, exist_ok=True)
        return job_dir

    @staticmethod
    def _ffconcat_path(path: Path) -> str:
        return str(path.resolve()).replace("'", "'\\''")
