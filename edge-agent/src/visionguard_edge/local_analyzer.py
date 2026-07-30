from __future__ import annotations

import ipaddress
import json
from collections.abc import Callable
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

from visionguard_edge.config import EdgeSettings
from visionguard_edge.local_analyzer_engine import (
    LocalAnalyzerEngine,
    Point,
)
from visionguard_edge.local_analyzer_runtime import (
    LocalAnalyzerRuntime,
    LocalAnalyzerRuntimeError,
)

MAX_JSON_BYTES = 16 * 1024
MAX_FRAME_BYTES = 5 * 1024 * 1024
LOCAL_REQUEST_HEADER = "X-VisionGuard-Local"


class LocalAnalyzerServerError(RuntimeError):
    """Safe standalone local-analyzer service error."""


class LocalAnalyzerServer:
    """Strict-loopback HTTP surface used directly by the local `/demo` page."""

    def __init__(
        self,
        *,
        runtime: LocalAnalyzerRuntime,
        host: str,
        port: int,
        allowed_origins: set[str],
    ) -> None:
        try:
            address = ipaddress.ip_address(host)
        except ValueError as exc:
            raise LocalAnalyzerServerError(
                "The local analyzer host must be a loopback IP."
            ) from exc
        if not address.is_loopback:
            raise LocalAnalyzerServerError("The local analyzer may bind only to loopback.")
        if not allowed_origins or any(
            not item.startswith(("http://", "https://")) for item in allowed_origins
        ):
            raise LocalAnalyzerServerError("At least one exact browser origin is required.")
        self.runtime = runtime
        self.allowed_origins = allowed_origins
        self.httpd = ThreadingHTTPServer((host, port), self._handler_factory())
        self.httpd.daemon_threads = True

    @property
    def address(self) -> tuple[str, int]:
        host, port = self.httpd.server_address[:2]
        return str(host), int(port)

    def serve_forever(self) -> None:
        try:
            self.httpd.serve_forever()
        finally:
            self.runtime.stop()
            self.httpd.server_close()

    def stop(self) -> None:
        self.httpd.shutdown()
        self.runtime.stop()
        self.httpd.server_close()

    def _handler_factory(self) -> Callable[..., BaseHTTPRequestHandler]:
        server = self

        class Handler(BaseHTTPRequestHandler):
            server_version = "VisionGuardLocalAnalyzer/1"

            def log_message(self, _format: str, *_args: object) -> None:
                return

            def do_OPTIONS(self) -> None:
                if not self._origin_allowed():
                    self._json(HTTPStatus.FORBIDDEN, {"error": "origin_not_allowed"})
                    return
                self.send_response(HTTPStatus.NO_CONTENT)
                self._cors_headers()
                self.send_header("Access-Control-Allow-Methods", "GET, POST, PUT, OPTIONS")
                self.send_header(
                    "Access-Control-Allow-Headers",
                    f"Content-Type, {LOCAL_REQUEST_HEADER}",
                )
                self.send_header("Access-Control-Max-Age", "600")
                self.end_headers()

            def do_GET(self) -> None:
                if not self._origin_allowed():
                    self._json(HTTPStatus.FORBIDDEN, {"error": "origin_not_allowed"})
                    return
                if self.path == "/v1/analyzer/health":
                    status = server.runtime.status()
                    self._json(
                        HTTPStatus.OK,
                        {
                            "status": "ok",
                            "model": status["model"],
                            "provider": status["provider"],
                            "tracker": status["tracker"],
                            "local_only": True,
                        },
                    )
                    return
                if self.path == "/v1/analyzer/status":
                    self._json(HTTPStatus.OK, server.runtime.status())
                    return
                if self.path == "/v1/analyzer/snapshot.jpg":
                    body = server.runtime.snapshot()
                    if body is None:
                        self._json(
                            HTTPStatus.SERVICE_UNAVAILABLE,
                            {"error": "preview_unavailable"},
                        )
                        return
                    self.send_response(HTTPStatus.OK)
                    self._cors_headers()
                    self.send_header("Content-Type", "image/jpeg")
                    self.send_header("Content-Length", str(len(body)))
                    self.send_header("Cache-Control", "no-store")
                    self.end_headers()
                    self.wfile.write(body)
                    return
                self._json(HTTPStatus.NOT_FOUND, {"error": "not_found"})

            def do_POST(self) -> None:
                if not self._authorized_local_request():
                    return
                try:
                    if self.path == "/v1/analyzer/browser/start":
                        payload = self._read_json()
                        self._json(
                            HTTPStatus.OK,
                            server.runtime.start_browser(str(payload.get("source", ""))),
                        )
                        return
                    if self.path == "/v1/analyzer/rtsp/start":
                        payload = self._read_json()
                        self._json(
                            HTTPStatus.OK,
                            server.runtime.start_rtsp(
                                url=str(payload.get("url", "")),
                                username=_optional_string(payload.get("username")),
                                password=_optional_string(payload.get("password")),
                                transport=str(payload.get("transport", "tcp")),
                            ),
                        )
                        return
                    if self.path == "/v1/analyzer/frame":
                        if self.headers.get_content_type() != "image/jpeg":
                            self._json(
                                HTTPStatus.UNSUPPORTED_MEDIA_TYPE,
                                {"error": "jpeg_required"},
                            )
                            return
                        body = self._read_body(MAX_FRAME_BYTES)
                        self._json(HTTPStatus.OK, server.runtime.process_jpeg(body))
                        return
                    if self.path == "/v1/analyzer/stop":
                        self._json(HTTPStatus.OK, server.runtime.stop())
                        return
                    if self.path == "/v1/analyzer/reset":
                        self._json(HTTPStatus.OK, server.runtime.reset())
                        return
                    self._json(HTTPStatus.NOT_FOUND, {"error": "not_found"})
                except (LocalAnalyzerServerError, LocalAnalyzerRuntimeError) as exc:
                    self._json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                except (ValueError, json.JSONDecodeError):
                    self._json(HTTPStatus.BAD_REQUEST, {"error": "invalid_request"})

            def do_PUT(self) -> None:
                if not self._authorized_local_request():
                    return
                if self.path != "/v1/analyzer/line":
                    self._json(HTTPStatus.NOT_FOUND, {"error": "not_found"})
                    return
                try:
                    payload = self._read_json()
                    self._json(
                        HTTPStatus.OK,
                        server.runtime.set_line(
                            _point(payload.get("start")),
                            _point(payload.get("end")),
                        ),
                    )
                except (LocalAnalyzerServerError, LocalAnalyzerRuntimeError) as exc:
                    self._json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                except (ValueError, TypeError, json.JSONDecodeError):
                    self._json(HTTPStatus.BAD_REQUEST, {"error": "invalid_counting_line"})

            def _authorized_local_request(self) -> bool:
                if not self._origin_allowed():
                    self._json(HTTPStatus.FORBIDDEN, {"error": "origin_not_allowed"})
                    return False
                if self.headers.get(LOCAL_REQUEST_HEADER) != "1":
                    self._json(HTTPStatus.FORBIDDEN, {"error": "local_marker_required"})
                    return False
                return True

            def _origin_allowed(self) -> bool:
                origin = self.headers.get("Origin")
                if origin is None:
                    return ipaddress.ip_address(self.client_address[0]).is_loopback
                return origin in server.allowed_origins

            def _read_json(self) -> dict[str, Any]:
                body = self._read_body(MAX_JSON_BYTES)
                payload = json.loads(body.decode("utf-8"))
                if not isinstance(payload, dict):
                    raise ValueError("JSON object required.")
                return payload

            def _read_body(self, maximum: int) -> bytes:
                length = int(self.headers.get("Content-Length", "0"))
                if length < 1 or length > maximum:
                    raise ValueError("Request body size is invalid.")
                body = self.rfile.read(length)
                if len(body) != length:
                    raise ValueError("Request body is incomplete.")
                return body

            def _cors_headers(self) -> None:
                origin = self.headers.get("Origin")
                if origin in server.allowed_origins:
                    self.send_header("Access-Control-Allow-Origin", origin)
                    self.send_header("Vary", "Origin")

            def _json(self, status: HTTPStatus, payload: dict[str, object]) -> None:
                body = json.dumps(payload, separators=(",", ":")).encode("utf-8")
                self.send_response(status)
                self._cors_headers()
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(body)

        return Handler


def run_local_analyzer(
    settings: EdgeSettings,
    *,
    host: str,
    port: int,
    allowed_origins: set[str],
) -> int:
    engine = LocalAnalyzerEngine.from_settings(settings)
    runtime = LocalAnalyzerRuntime(
        engine,
        ffmpeg_path=settings.ffmpeg_path,
        ffprobe_path=settings.ffprobe_path,
        sample_fps=settings.ai_inference_fps,
        probe_timeout_seconds=settings.rtsp_probe_timeout_seconds,
        read_timeout_seconds=settings.rtsp_read_timeout_seconds,
        max_frame_age_ms=settings.ai_max_frame_age_ms,
    )
    server = LocalAnalyzerServer(
        runtime=runtime,
        host=host,
        port=port,
        allowed_origins=allowed_origins,
    )
    print(
        json.dumps(
            {
                "status": "ready",
                "host": server.address[0],
                "port": server.address[1],
                "local_only": True,
                "model": engine.status()["model"],
                "provider": engine.status()["provider"],
            },
            separators=(",", ":"),
        )
    )
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        server.stop()
    return 0


def _optional_string(value: object) -> str | None:
    if value is None:
        return None
    text = str(value)
    return text if text else None


def _point(value: object) -> Point:
    if not isinstance(value, dict):
        raise ValueError("Point object required.")
    return float(value["x"]), float(value["y"])
