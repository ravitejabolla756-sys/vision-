from __future__ import annotations

import http.client
import io
import json
import threading
import time
import uuid

from PIL import Image

from visionguard_edge.detection.contracts import (
    BoundingBox,
    Detection,
    FramePacket,
    InferenceResult,
)
from visionguard_edge.local_analyzer import (
    LOCAL_REQUEST_HEADER,
    LocalAnalyzerRuntime,
    LocalAnalyzerServer,
)
from visionguard_edge.local_analyzer_engine import LocalAnalyzerEngine
from visionguard_edge.rtsp import LocalFrame, StreamReaderError


class SequenceDetector:
    name = "approved-test-detector"
    version = "1.0.0"

    def __init__(self, frames: list[tuple[Detection, ...]]) -> None:
        self.frames = frames
        self.index = 0

    def detect(self, packet: FramePacket) -> InferenceResult:
        detections = self.frames[min(self.index, len(self.frames) - 1)]
        self.index += 1
        return InferenceResult(
            camera_id=packet.camera_id,
            frame_timestamp=packet.captured_at,
            model_name=self.name,
            model_version=self.version,
            inference_duration_ms=4.25,
            detections=detections,
        )


def _detection(
    class_id: int,
    class_name: str,
    *,
    x1: float,
    y1: float,
    x2: float,
    y2: float,
) -> Detection:
    return Detection(
        class_id=class_id,
        class_name=class_name,
        confidence=0.91,
        bounding_box=BoundingBox(x1=x1, y1=y1, x2=x2, y2=y2),
    )


def _person(y1: float, y2: float) -> Detection:
    return _detection(0, "person", x1=0.4, y1=y1, x2=0.6, y2=y2)


def _process(engine: LocalAnalyzerEngine, timestamp: float) -> dict[str, object]:
    return engine.process_rgb(
        buffer=bytes(30 * 30 * 3),
        width=30,
        height=30,
        captured_at=timestamp,
    )


def test_engine_tracks_and_counts_one_crossing_per_track() -> None:
    detector = SequenceDetector(
        [
            (_person(0.15, 0.42),),
            (_person(0.21, 0.48),),
            (_person(0.31, 0.58),),
            (_person(0.32, 0.59),),
        ]
    )
    engine = LocalAnalyzerEngine(detector)
    engine.set_line((0.1, 0.5), (0.9, 0.5))

    first = _process(engine, 1.0)
    _process(engine, 2.0)
    crossed = _process(engine, 3.0)
    repeated = _process(engine, 4.0)

    assert first["visible_people"] == 0
    assert crossed["entries"] == 1
    assert crossed["exits"] == 0
    assert repeated["entries"] == 1
    tracks = repeated["tracks"]
    assert isinstance(tracks, list)
    assert tracks[0]["track_id"] == "P-1"
    assert tracks[0]["class_name"] == "person"


def test_engine_keeps_people_and_vehicle_track_namespaces_separate() -> None:
    detector = SequenceDetector(
        [
            (
                _person(0.2, 0.45),
                _detection(2, "car", x1=0.1, y1=0.2, x2=0.3, y2=0.45),
            )
        ]
    )
    engine = LocalAnalyzerEngine(detector)
    _process(engine, 1.0)
    payload = _process(engine, 2.0)

    assert payload["visible_people"] == 1
    assert payload["visible_vehicles"] == 1
    tracks = payload["tracks"]
    assert isinstance(tracks, list)
    assert {item["track_id"] for item in tracks} == {"P-1", "V-2"}


def test_reset_clears_counts_tracks_and_line() -> None:
    engine = LocalAnalyzerEngine(SequenceDetector([(_person(0.2, 0.45),)]))
    engine.set_line((0.1, 0.5), (0.9, 0.5))
    _process(engine, 1.0)

    payload = engine.reset()

    assert payload["entries"] == 0
    assert payload["exits"] == 0
    assert payload["tracks"] == []
    assert payload["line"] is None


def test_http_service_requires_local_marker_and_processes_jpeg() -> None:
    engine = LocalAnalyzerEngine(SequenceDetector([(_person(0.2, 0.45),)]))
    runtime = LocalAnalyzerRuntime(engine)
    server = LocalAnalyzerServer(
        runtime=runtime,
        host="127.0.0.1",
        port=0,
        allowed_origins={"http://localhost:3000"},
    )
    thread = threading.Thread(target=server.httpd.serve_forever, daemon=True)
    thread.start()
    host, port = server.address
    connection = http.client.HTTPConnection(host, port, timeout=5)
    origin_headers = {
        "Origin": "http://localhost:3000",
        "Content-Type": "application/json",
    }
    try:
        connection.request(
            "POST",
            "/v1/analyzer/browser/start",
            body=json.dumps({"source": "upload"}),
            headers=origin_headers,
        )
        assert connection.getresponse().status == 403

        connection.request(
            "POST",
            "/v1/analyzer/browser/start",
            body=json.dumps({"source": "upload"}),
            headers={**origin_headers, LOCAL_REQUEST_HEADER: "1"},
        )
        assert connection.getresponse().status == 200

        image = Image.new("RGB", (30, 30), color=(10, 20, 30))
        output = io.BytesIO()
        image.save(output, format="JPEG")
        connection.request(
            "POST",
            "/v1/analyzer/frame",
            body=output.getvalue(),
            headers={
                "Origin": "http://localhost:3000",
                "Content-Type": "image/jpeg",
                LOCAL_REQUEST_HEADER: "1",
            },
        )
        first_response = connection.getresponse()
        assert first_response.status == 200
        first_response.read()
        connection.request(
            "POST",
            "/v1/analyzer/frame",
            body=output.getvalue(),
            headers={
                "Origin": "http://localhost:3000",
                "Content-Type": "image/jpeg",
                LOCAL_REQUEST_HEADER: "1",
            },
        )
        response = connection.getresponse()
        payload = json.loads(response.read())
        assert response.status == 200
        assert payload["visible_people"] == 1
        assert payload["tracks"][0]["track_id"] == "P-1"
        assert "rtsp" not in json.dumps(payload).lower()
    finally:
        connection.close()
        server.httpd.shutdown()
        server.httpd.server_close()
        runtime.stop()
        thread.join(timeout=5)
        time.sleep(0.01)


def test_server_rejects_non_loopback_binding() -> None:
    engine = LocalAnalyzerEngine(SequenceDetector([()]))
    runtime = LocalAnalyzerRuntime(engine)

    try:
        LocalAnalyzerServer(
            runtime=runtime,
            host="0.0.0.0",
            port=0,
            allowed_origins={"http://localhost:3000"},
        )
    except RuntimeError as exc:
        assert "loopback" in str(exc).lower()
    else:
        raise AssertionError("Non-loopback local analyzer binding was accepted.")


def test_health_endpoint_remains_available_after_startup() -> None:
    engine = LocalAnalyzerEngine(SequenceDetector([()]))
    runtime = LocalAnalyzerRuntime(engine)
    server = LocalAnalyzerServer(
        runtime=runtime,
        host="127.0.0.1",
        port=0,
        allowed_origins={"http://localhost:3000"},
    )
    thread = threading.Thread(target=server.httpd.serve_forever, daemon=True)
    thread.start()
    host, port = server.address
    connection = http.client.HTTPConnection(host, port, timeout=5)
    try:
        time.sleep(0.05)
        assert thread.is_alive()
        connection.request(
            "GET",
            "/v1/analyzer/health",
            headers={"Origin": "http://localhost:3000"},
        )
        response = connection.getresponse()
        payload = json.loads(response.read())
        assert response.status == 200
        assert payload["status"] == "ok"
        assert thread.is_alive()
    finally:
        connection.close()
        server.httpd.shutdown()
        server.httpd.server_close()
        runtime.stop()
        thread.join(timeout=5)


def _local_frame(sequence: int, *, age_seconds: float = 0.0) -> LocalFrame:
    return LocalFrame(
        camera_id=uuid.UUID("00000000-0000-0000-0000-000000000001"),
        sequence=sequence,
        captured_monotonic=time.monotonic() - age_seconds,
        captured_utc=time.time() - age_seconds,
        width=2,
        height=2,
        pixel_format="rgb24",
        buffer=bytes(2 * 2 * 3),
    )


class PausedSequenceReader:
    def __init__(self) -> None:
        self.two_frames_read = threading.Event()
        self.release = threading.Event()
        self.read_count = 0

    def read_frame(self, _camera_id: uuid.UUID, sequence: int) -> LocalFrame:
        self.read_count += 1
        if self.read_count <= 2:
            if self.read_count == 2:
                self.two_frames_read.set()
            return _local_frame(sequence)
        self.release.wait(timeout=2)
        raise StreamReaderError("stopped")

    def stop(self) -> None:
        self.release.set()


def test_rtsp_capture_queue_keeps_only_the_latest_frame() -> None:
    engine = LocalAnalyzerEngine(SequenceDetector([()]))
    runtime = LocalAnalyzerRuntime(engine)
    reader = PausedSequenceReader()
    runtime._reader = reader  # noqa: SLF001 - deterministic bounded-queue test
    runtime._source = "rtsp"  # noqa: SLF001
    runtime._stop_event.clear()  # noqa: SLF001
    capture = threading.Thread(target=runtime._capture_loop, daemon=True)  # noqa: SLF001
    runtime._capture_thread = capture  # noqa: SLF001
    capture.start()
    try:
        assert reader.two_frames_read.wait(timeout=2)
        status = runtime.status()
        assert status["frames_received"] == 2
        assert status["frames_dropped"] == 1
        assert status["capture_queue_depth"] == 1
        assert runtime._pending_frame is not None  # noqa: SLF001
        assert runtime._pending_frame.sequence == 2  # noqa: SLF001
    finally:
        runtime.stop()
        capture.join(timeout=2)


def test_stale_rtsp_frame_is_dropped_before_inference() -> None:
    detector = SequenceDetector([(_person(0.2, 0.45),)])
    engine = LocalAnalyzerEngine(detector)
    runtime = LocalAnalyzerRuntime(engine, max_frame_age_ms=25.0)
    runtime._source = "rtsp"  # noqa: SLF001
    runtime._stop_event.clear()  # noqa: SLF001
    with runtime._condition:  # noqa: SLF001
        runtime._pending_frame = _local_frame(7, age_seconds=1.0)  # noqa: SLF001
    inference = threading.Thread(target=runtime._inference_loop, daemon=True)  # noqa: SLF001
    runtime._inference_thread = inference  # noqa: SLF001
    inference.start()
    try:
        deadline = time.monotonic() + 2
        while runtime.status()["frames_dropped"] != 1 and time.monotonic() < deadline:
            time.sleep(0.01)
        assert runtime.status()["frames_dropped"] == 1
        assert runtime.status()["frames_processed"] == 0
        assert detector.index == 0
    finally:
        runtime.stop()
        inference.join(timeout=2)
