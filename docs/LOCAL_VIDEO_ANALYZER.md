# Local Vision OS Video Analyzer

The `/demo` page is a standalone local analysis workspace. It does not require a pilot workspace,
Edge pairing, camera registration, or a Demo asset identifier.

## Privacy boundary

- The browser connects only to `http://127.0.0.1:8766`.
- Uploaded videos remain browser object URLs and are never posted as complete files.
- The browser samples bounded JPEG frames from uploaded videos and the laptop webcam directly to
  the loopback analyzer.
- RTSP URLs, usernames, and passwords are submitted only to the loopback analyzer and remain in
  process memory for the active session.
- The local analyzer does not call the Vision OS backend, event APIs, media APIs, or object storage.
- The analyzer binds only to a loopback IP, enforces an exact browser-origin allowlist, and requires
  a custom local-request header for state-changing requests.

Privileged operating-system process inspection can still reveal an RTSP URL while FFmpeg is
running. Restrict access to the workstation and use a dedicated read-only camera account.

## Start

Configure the approved detector in the local `.env`, including its documented model name and
matching SHA-256. Select `onnx_cpu` or `openvino` through the shared provider configuration. Strict
OpenVINO GPU mode refuses CPU or mock fallback. The analyzer refuses to start without an enabled,
checksum-validated local model.

```powershell
uv run --directory edge-agent visionguard-edge local-analyzer
```

Then open:

```text
http://localhost:3000/demo
```

The service defaults to `127.0.0.1:8766` and allows the local frontend origins
`http://localhost:3000` and `http://127.0.0.1:3000`.

## Sources

- **Upload Video:** The browser plays the local file and sends sampled JPEG frames to loopback.
- **Laptop Webcam:** The browser requests video-only permission and sends sampled JPEG frames to
  loopback.
- **RTSP URL:** The local analyzer validates the RTSP/RTSPS URL, rejects embedded credentials,
  decodes with FFmpeg, and returns a bounded local JPEG preview.

The selected shared detector runs once per sampled frame. One confirmed ByteTrack-compatible
tracker preserves native person and vehicle classes and feeds the canonical Phase 17 counter.
Track identifiers are session-local anonymous labels such as `P-1` and `V-2`; they do not identify
people or vehicles.

## Counting

Click two points on the preview to create the single active normalized counting line. Changing the
line resets totals. A stable tracked visit is counted at most once per direction when its bottom-center movement
segment crosses the finite line beyond the configured hysteresis band. The line's drawn direction
determines entry versus exit.

`Stop` ends capture while retaining current totals. `Reset` stops capture and clears the line,
tracks, media references, credentials, and totals.

## Acceptance boundary

This workspace displays real model and tracker output. It does not establish production accuracy.
Validate detection and directional counts against properly licensed, manually annotated footage
from the intended camera angle before making accuracy or readiness claims.
