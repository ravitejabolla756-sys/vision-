from __future__ import annotations

import hmac
import io
import json
import ssl
import threading
import uuid
from collections.abc import Callable
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

from PIL import Image

from visionguard_edge.credentials import (
    CameraCredentialStore,
    CredentialStoreError,
    credential_from_url,
)
from visionguard_edge.streams import CameraStreamManager

MAX_REQUEST_BYTES = 16 * 1024


class LocalControlConfigurationError(ValueError):
    pass


class LocalControlServer:
    """Authenticated, local-only camera setup and bounded preview service."""

    def __init__(
        self,
        *,
        manager: CameraStreamManager,
        credential_store: CameraCredentialStore,
        host: str,
        port: int,
        token: str,
        allowed_origins: set[str],
        tls_cert_file: str | None = None,
        tls_key_file: str | None = None,
    ) -> None:
        if len(token) < 32:
            raise LocalControlConfigurationError(
                "The local control token must be at least 32 characters."
            )
        if not allowed_origins:
            raise LocalControlConfigurationError("At least one exact browser origin is required.")
        if (tls_cert_file is None) != (tls_key_file is None):
            raise LocalControlConfigurationError("Both TLS certificate and key files are required.")
        self.manager = manager
        self.credential_store = credential_store
        self.token = token
        self.allowed_origins = allowed_origins
        self.httpd = ThreadingHTTPServer((host, port), self._handler_factory())
        self.httpd.daemon_threads = True
        if tls_cert_file and tls_key_file:
            context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            context.load_cert_chain(tls_cert_file, tls_key_file)
            self.httpd.socket = context.wrap_socket(self.httpd.socket, server_side=True)
        self._thread: threading.Thread | None = None

    @property
    def address(self) -> tuple[str, int]:
        host, port = self.httpd.server_address[:2]
        return str(host), int(port)

    def start(self) -> None:
        if self._thread is not None:
            return
        self._thread = threading.Thread(
            target=self.httpd.serve_forever,
            name="visionguard-local-control",
            daemon=True,
        )
        self._thread.start()

    def stop(self) -> None:
        if self._thread is None:
            return
        self.httpd.shutdown()
        self.httpd.server_close()
        self._thread.join(timeout=5.0)
        self._thread = None

    def _handler_factory(self) -> Callable[..., BaseHTTPRequestHandler]:
        server = self

        class Handler(BaseHTTPRequestHandler):
            server_version = "VisionGuardEdge/1"

            def log_message(self, _format: str, *_args: object) -> None:
                return

            def do_OPTIONS(self) -> None:
                if not self._origin_allowed():
                    self._json(HTTPStatus.FORBIDDEN, {"error": "origin_not_allowed"})
                    return
                self.send_response(HTTPStatus.NO_CONTENT)
                self._cors_headers()
                self.send_header("Access-Control-Allow-Methods", "GET, PUT, DELETE, OPTIONS")
                self.send_header("Access-Control-Allow-Headers", "Authorization, Content-Type")
                self.send_header("Access-Control-Max-Age", "600")
                self.end_headers()

            def do_GET(self) -> None:
                camera_id, resource = self._route()
                if camera_id is None or not self._authorized():
                    return
                try:
                    frame, telemetry = server.manager.local_camera_state(camera_id)
                except KeyError:
                    self._json(HTTPStatus.NOT_FOUND, {"error": "camera_not_configured"})
                    return
                if resource == "status":
                    status = server.credential_store.status(camera_id)
                    self._json(
                        HTTPStatus.OK,
                        {**telemetry, "credentials_configured": status.configured},
                    )
                    return
                if resource == "snapshot.jpg":
                    if frame is None:
                        self._json(HTTPStatus.SERVICE_UNAVAILABLE, {"error": "preview_unavailable"})
                        return
                    image = Image.frombytes("RGB", (frame.width, frame.height), frame.buffer)
                    image.thumbnail((1280, 720))
                    output = io.BytesIO()
                    image.save(output, format="JPEG", quality=78, optimize=True)
                    body = output.getvalue()
                    self.send_response(HTTPStatus.OK)
                    self._cors_headers()
                    self.send_header("Content-Type", "image/jpeg")
                    self.send_header("Content-Length", str(len(body)))
                    self.send_header("Cache-Control", "no-store")
                    self.end_headers()
                    self.wfile.write(body)
                    return
                self._json(HTTPStatus.NOT_FOUND, {"error": "not_found"})

            def do_PUT(self) -> None:
                camera_id, resource = self._route()
                if camera_id is None or not self._authorized():
                    return
                if resource != "credentials":
                    self._json(HTTPStatus.NOT_FOUND, {"error": "not_found"})
                    return
                try:
                    server.manager.local_camera_state(camera_id)
                    payload = self._read_json()
                    credential = credential_from_url(
                        camera_id=camera_id,
                        url=str(payload.get("url", "")),
                        username=_optional_string(payload.get("username")),
                        password=_optional_string(payload.get("password")),
                        transport=str(payload.get("transport", "tcp")),
                    )
                    status = server.credential_store.set(credential)
                except (KeyError, ValueError, CredentialStoreError):
                    self._json(HTTPStatus.BAD_REQUEST, {"error": "invalid_camera_configuration"})
                    return
                self._json(
                    HTTPStatus.OK,
                    {"camera_id": str(status.camera_id), "configured": status.configured},
                )

            def do_DELETE(self) -> None:
                camera_id, resource = self._route()
                if camera_id is None or not self._authorized():
                    return
                if resource != "credentials":
                    self._json(HTTPStatus.NOT_FOUND, {"error": "not_found"})
                    return
                try:
                    server.manager.local_camera_state(camera_id)
                except KeyError:
                    self._json(HTTPStatus.NOT_FOUND, {"error": "camera_not_configured"})
                    return
                self._json(
                    HTTPStatus.OK,
                    {
                        "camera_id": str(camera_id),
                        "deleted": server.credential_store.delete(camera_id),
                    },
                )

            def _route(self) -> tuple[uuid.UUID | None, str | None]:
                parts = self.path.split("?", 1)[0].strip("/").split("/")
                if len(parts) != 4 or parts[:2] != ["v1", "cameras"]:
                    self._json(HTTPStatus.NOT_FOUND, {"error": "not_found"})
                    return None, None
                try:
                    return uuid.UUID(parts[2]), parts[3]
                except ValueError:
                    self._json(HTTPStatus.BAD_REQUEST, {"error": "invalid_camera_id"})
                    return None, None

            def _authorized(self) -> bool:
                if not self._origin_allowed():
                    self._json(HTTPStatus.FORBIDDEN, {"error": "origin_not_allowed"})
                    return False
                supplied = self.headers.get("Authorization", "").removeprefix("Bearer ")
                if not hmac.compare_digest(supplied, server.token):
                    self._json(HTTPStatus.UNAUTHORIZED, {"error": "unauthorized"})
                    return False
                return True

            def _origin_allowed(self) -> bool:
                origin = self.headers.get("Origin")
                return origin is not None and origin in server.allowed_origins

            def _cors_headers(self) -> None:
                origin = self.headers.get("Origin")
                if origin in server.allowed_origins:
                    self.send_header("Access-Control-Allow-Origin", origin)
                    self.send_header("Vary", "Origin")

            def _read_json(self) -> dict[str, Any]:
                size = int(self.headers.get("Content-Length", "0"))
                if size < 2 or size > MAX_REQUEST_BYTES:
                    raise ValueError("invalid request size")
                value = json.loads(self.rfile.read(size))
                if not isinstance(value, dict):
                    raise ValueError("JSON object required")
                return value

            def _json(self, status: HTTPStatus, payload: dict[str, Any]) -> None:
                body = json.dumps(payload, separators=(",", ":")).encode()
                self.send_response(status)
                self._cors_headers()
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(body)

        return Handler


def _optional_string(value: object) -> str | None:
    return value if isinstance(value, str) and value else None
