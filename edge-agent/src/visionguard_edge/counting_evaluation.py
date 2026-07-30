from __future__ import annotations

import csv
import json
import math
import os
import statistics
import subprocess
import time
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import IO

from PIL import Image, ImageDraw

from visionguard_edge.config import EdgeSettings
from visionguard_edge.local_analyzer_engine import LocalAnalyzerEngine


class CountingEvaluationError(RuntimeError):
    """Safe local evaluation failure."""


@dataclass(frozen=True, slots=True)
class VideoInfo:
    width: int
    height: int
    source_fps: float


def run_counting_video_evaluation(
    *,
    settings: EdgeSettings,
    video_path: Path,
    output_directory: Path,
    provider: str,
    device: str,
    strict_provider: bool,
    profile: str,
    inference_fps: float,
    max_frames: int | None,
    line_start: tuple[float, float] = (0.05, 0.55),
    line_end: tuple[float, float] = (0.95, 0.55),
) -> dict[str, object]:
    if not video_path.is_file():
        raise CountingEvaluationError("Evaluation video does not exist.")
    if inference_fps <= 0:
        raise CountingEvaluationError("Evaluation inference FPS must be positive.")
    output_directory.mkdir(parents=True, exist_ok=True)
    info = _probe_video(settings.ffprobe_path, video_path)
    runtime_settings = settings.model_copy(
        update={
            "ai_enabled": True,
            "detector_provider": provider,
            "detector_strict": strict_provider,
            "openvino_device": device,
            "detection_profile": profile,
            "ai_inference_fps": inference_fps,
            "allow_provider_fallback": not strict_provider,
        }
    )
    engine = LocalAnalyzerEngine.from_settings(runtime_settings)
    engine.set_line(line_start, line_end)
    annotated_path = output_directory / (
        f"{video_path.stem}-{provider}-{device.lower()}-annotated.mp4"
    )
    report_path = output_directory / f"{video_path.stem}-{provider}-{device.lower()}-report.json"
    csv_path = output_directory / f"{video_path.stem}-{provider}-{device.lower()}-tracks.csv"
    decoder = _start_decoder(settings.ffmpeg_path, video_path, inference_fps)
    encoder = _start_encoder(
        settings.ffmpeg_path,
        annotated_path,
        width=info.width,
        height=info.height,
        fps=inference_fps,
    )
    if decoder.stdout is None or encoder.stdin is None:
        _stop_process(decoder)
        _stop_process(encoder)
        raise CountingEvaluationError("FFmpeg evaluation pipes are unavailable.")
    started_wall = time.perf_counter()
    started_cpu = time.process_time()
    inference_samples: list[float] = []
    frame_age_samples: list[float] = []
    detections_by_class: Counter[str] = Counter()
    unique_track_ids: set[str] = set()
    frames = 0
    final_payload: dict[str, object] = engine.status()
    try:
        with csv_path.open("w", newline="", encoding="utf-8") as csv_handle:
            writer = csv.DictWriter(
                csv_handle,
                fieldnames=(
                    "frame_id",
                    "timestamp_seconds",
                    "track_id",
                    "class_name",
                    "original_model_class",
                    "confidence",
                    "x1",
                    "y1",
                    "x2",
                    "y2",
                ),
            )
            writer.writeheader()
            while max_frames is None or frames < max_frames:
                raw = _read_exact(decoder.stdout, info.width * info.height * 3)
                if raw is None:
                    break
                frames += 1
                captured_at = time.time()
                final_payload = engine.process_rgb(
                    buffer=raw,
                    width=info.width,
                    height=info.height,
                    captured_at=captured_at,
                    frame_id=frames,
                )
                inference_value = final_payload.get("inference_duration_ms")
                frame_age_value = final_payload.get("frame_age_ms")
                if isinstance(inference_value, (int, float)):
                    inference_samples.append(float(inference_value))
                if isinstance(frame_age_value, (int, float)):
                    frame_age_samples.append(float(frame_age_value))
                tracks = final_payload.get("tracks")
                if not isinstance(tracks, list):
                    tracks = []
                for track in tracks:
                    if not isinstance(track, dict):
                        continue
                    track_id = str(track.get("track_id", ""))
                    class_name = str(track.get("class_name", "unknown"))
                    box = track.get("box")
                    if not isinstance(box, dict):
                        continue
                    unique_track_ids.add(track_id)
                    detections_by_class[class_name] += 1
                    writer.writerow(
                        {
                            "frame_id": frames,
                            "timestamp_seconds": round((frames - 1) / inference_fps, 4),
                            "track_id": track_id,
                            "class_name": class_name,
                            "original_model_class": track.get("original_model_class"),
                            "confidence": track.get("confidence"),
                            "x1": box.get("x1"),
                            "y1": box.get("y1"),
                            "x2": box.get("x2"),
                            "y2": box.get("y2"),
                        }
                    )
                annotated = _annotate_frame(raw, info, final_payload)
                encoder.stdin.write(annotated)
    except (OSError, ValueError) as exc:
        raise CountingEvaluationError("Local counting evaluation failed.") from exc
    finally:
        if encoder.stdin is not None:
            try:
                encoder.stdin.close()
            except OSError:
                pass
        _stop_process(decoder)
        encoder_code = encoder.wait(timeout=30)
        if encoder_code != 0:
            raise CountingEvaluationError("FFmpeg could not encode the annotated evaluation video.")
    elapsed = max(time.perf_counter() - started_wall, 1e-9)
    cpu_elapsed = max(time.process_time() - started_cpu, 0.0)
    provider_status = final_payload.get("provider")
    report: dict[str, object] = {
        "schema_version": "1.0",
        "video": video_path.name,
        "profile": profile,
        "source_fps": info.source_fps,
        "sampled_fps": inference_fps,
        "frames_processed": frames,
        "frames_dropped": 0,
        "selected_provider": (
            provider_status.get("active_provider")
            if isinstance(provider_status, dict)
            else "unavailable"
        ),
        "selected_openvino_device": (
            provider_status.get("device") if isinstance(provider_status, dict) else None
        ),
        "model": final_payload.get("model"),
        "tracker": final_payload.get("tracker"),
        "average_inference_fps": round(frames / elapsed, 3),
        "average_inference_ms": _mean(inference_samples),
        "p95_inference_ms": _percentile(inference_samples, 0.95),
        "average_frame_age_ms": _mean(frame_age_samples),
        "p95_frame_age_ms": _percentile(frame_age_samples, 0.95),
        "cpu_utilization_percent": round(
            min(100.0, cpu_elapsed / elapsed / max(1, os.cpu_count() or 1) * 100.0),
            3,
        ),
        "intel_gpu_utilization_percent": None,
        "detections_by_class": dict(sorted(detections_by_class.items())),
        "confirmed_track_count": len(unique_track_ids),
        "visible_by_class": final_payload.get("visible_by_class"),
        "unique_visits_by_class": final_payload.get("unique_visits_by_class"),
        "entries_by_class": final_payload.get("entries_by_class"),
        "exits_by_class": final_payload.get("exits_by_class"),
        "id_switch_count": None,
        "false_detection_count": None,
        "duplicate_count": None,
        "ground_truth_available": False,
        "limitations": [
            "ID switches, false detections, and duplicate count errors require "
            "licensed annotations.",
            "Offline frame age is processing age, not RTSP capture-to-display latency.",
            "Runtime acceleration does not establish detection accuracy.",
        ],
        "artifacts": {
            "annotated_video": str(annotated_path),
            "track_csv": str(csv_path),
            "report_json": str(report_path),
        },
    }
    report_path.write_text(json.dumps(report, indent=2, sort_keys=True), encoding="utf-8")
    return report


def _probe_video(ffprobe_path: str, video_path: Path) -> VideoInfo:
    command = [
        ffprobe_path,
        "-v",
        "error",
        "-select_streams",
        "v:0",
        "-show_entries",
        "stream=width,height,avg_frame_rate",
        "-of",
        "json",
        str(video_path),
    ]
    try:
        result = subprocess.run(command, capture_output=True, check=False, timeout=30)
        payload = json.loads(result.stdout.decode("utf-8"))
        stream = payload["streams"][0]
        width = int(stream["width"])
        height = int(stream["height"])
        numerator, denominator = str(stream["avg_frame_rate"]).split("/", maxsplit=1)
        fps = float(numerator) / float(denominator)
    except (OSError, ValueError, KeyError, IndexError, subprocess.TimeoutExpired) as exc:
        raise CountingEvaluationError("Unable to inspect the local evaluation video.") from exc
    if result.returncode != 0 or width < 1 or height < 1 or not math.isfinite(fps):
        raise CountingEvaluationError("The local evaluation video metadata is invalid.")
    return VideoInfo(width=width, height=height, source_fps=fps)


def _start_decoder(ffmpeg_path: str, video_path: Path, fps: float) -> subprocess.Popen[bytes]:
    command = [
        ffmpeg_path,
        "-hide_banner",
        "-loglevel",
        "error",
        "-i",
        str(video_path),
        "-an",
        "-vf",
        f"fps={fps}",
        "-f",
        "rawvideo",
        "-pix_fmt",
        "rgb24",
        "pipe:1",
    ]
    try:
        return subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    except OSError as exc:
        raise CountingEvaluationError("FFmpeg decoder is unavailable.") from exc


def _start_encoder(
    ffmpeg_path: str,
    output_path: Path,
    *,
    width: int,
    height: int,
    fps: float,
) -> subprocess.Popen[bytes]:
    command = [
        ffmpeg_path,
        "-hide_banner",
        "-loglevel",
        "error",
        "-y",
        "-f",
        "rawvideo",
        "-pix_fmt",
        "rgb24",
        "-s",
        f"{width}x{height}",
        "-r",
        str(fps),
        "-i",
        "pipe:0",
        "-an",
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-pix_fmt",
        "yuv420p",
        str(output_path),
    ]
    try:
        return subprocess.Popen(command, stdin=subprocess.PIPE, stderr=subprocess.DEVNULL)
    except OSError as exc:
        raise CountingEvaluationError("FFmpeg encoder is unavailable.") from exc


def _read_exact(stream: IO[bytes], size: int) -> bytes | None:
    chunks: list[bytes] = []
    remaining = size
    while remaining > 0:
        chunk = stream.read(remaining)
        if not chunk:
            return None if not chunks else None
        chunks.append(chunk)
        remaining -= len(chunk)
    return b"".join(chunks)


def _annotate_frame(raw: bytes, info: VideoInfo, payload: dict[str, object]) -> bytes:
    image = Image.frombytes("RGB", (info.width, info.height), raw)
    draw = ImageDraw.Draw(image)
    tracks = payload.get("tracks")
    if isinstance(tracks, list):
        for track in tracks:
            if not isinstance(track, dict) or not isinstance(track.get("box"), dict):
                continue
            box = track["box"]
            x1 = float(box.get("x1", 0.0)) * info.width
            y1 = float(box.get("y1", 0.0)) * info.height
            x2 = float(box.get("x2", 0.0)) * info.width
            y2 = float(box.get("y2", 0.0)) * info.height
            color = "cyan" if track.get("class_name") == "person" else "yellow"
            draw.rectangle((x1, y1, x2, y2), outline=color, width=3)
            draw.text(
                (x1, max(0, y1 - 14)),
                f"{track.get('class_name')} {track.get('track_id')}",
                fill=color,
            )
    line = payload.get("line")
    if (
        isinstance(line, dict)
        and isinstance(line.get("start"), dict)
        and isinstance(line.get("end"), dict)
    ):
        start = line["start"]
        end = line["end"]
        draw.line(
            (
                float(start.get("x", 0.0)) * info.width,
                float(start.get("y", 0.0)) * info.height,
                float(end.get("x", 0.0)) * info.width,
                float(end.get("y", 0.0)) * info.height,
            ),
            fill="red",
            width=4,
        )
    return image.tobytes()


def _stop_process(process: subprocess.Popen[bytes]) -> None:
    if process.poll() is not None:
        return
    try:
        process.terminate()
        process.wait(timeout=5)
    except (OSError, subprocess.TimeoutExpired):
        process.kill()
        process.wait(timeout=5)


def _mean(values: list[float]) -> float | None:
    return None if not values else round(statistics.fmean(values), 3)


def _percentile(values: list[float], fraction: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    index = max(0, min(len(ordered) - 1, math.ceil(len(ordered) * fraction) - 1))
    return round(ordered[index], 3)
