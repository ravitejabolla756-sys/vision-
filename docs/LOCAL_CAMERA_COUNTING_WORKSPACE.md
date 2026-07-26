# Local Camera Counting Workspace

## Purpose

The Cameras page now provides an operator workspace for the real workflow:

1. Register safe camera metadata against a paired Edge Agent.
2. Connect the browser directly to that Edge Agent.
3. Store RTSP credentials in the Edge encrypted credential store.
4. View a bounded, low-FPS local JPEG preview with anonymous detection boxes and counts.
5. Draw directional people or vehicle counting lines with two clicks.
6. Save normalized line coordinates to the tenant-scoped cloud configuration.
7. Let the Edge Agent apply the new configuration revision and count tracked crossings.

The cloud never receives RTSP URLs, camera usernames, camera passwords, the local-control token,
continuous preview frames, track identifiers, faces, or licence plates.

## Edge configuration

Create a unique random token of at least 32 characters and keep it on the Edge host. Do not commit
it to `.env`, documentation, screenshots, or support tickets.

```text
EDGE_AGENT_LOCAL_CONTROL_ENABLED=true
EDGE_AGENT_LOCAL_CONTROL_HOST=127.0.0.1
EDGE_AGENT_LOCAL_CONTROL_PORT=8765
EDGE_AGENT_LOCAL_CONTROL_TOKEN=<unique-random-secret-at-least-32-characters>
EDGE_AGENT_LOCAL_CONTROL_ALLOWED_ORIGINS=http://localhost:3000
```

Start the normal production runtime with `visionguard-edge serve`. The local control listener starts
and stops with the multi-camera runtime. It is disabled by default.

For a browser on another computer, do not expose plain HTTP on the LAN. Configure a site-owned TLS
certificate and key, bind to the required LAN interface, and allow only the exact Vision OS browser
origin:

```text
EDGE_AGENT_LOCAL_CONTROL_HOST=0.0.0.0
EDGE_AGENT_LOCAL_CONTROL_TLS_CERT_FILE=C:/secure/edge-preview.crt
EDGE_AGENT_LOCAL_CONTROL_TLS_KEY_FILE=C:/secure/edge-preview.key
EDGE_AGENT_LOCAL_CONTROL_ALLOWED_ORIGINS=https://vision.example.com
```

Non-loopback production configuration without TLS is rejected. Firewall access should be limited to
the operator network. The browser token is held only in component memory and is cleared on reload.

## Camera setup

- Pair the Edge Agent and create the camera metadata in Vision OS first.
- Open **Cameras ? Open live counting workspace**.
- Enter the local Edge URL and access token, then connect the preview.
- Enter an RTSP URL without embedded user information. Enter username and password separately.
- Click **Save to Edge only**. The password field is cleared after success.
- Select people or vehicles and the crossing direction.
- Click the two ends of the desired line on the preview and save the counting configuration.

The Edge config sync resets affected stream state when the configuration revision changes. Counts
shown before and after that reset must not be added together without an external reporting window.

## Current acceptance boundary

This implements and tests the configuration and secure local-preview path. It does not prove counting
accuracy on a specific camera. Pilot acceptance still requires the real ONNX model, target camera
angle, annotated footage, directional crossing comparison, and false-count measurement. The current
preview is bounded JPEG polling rather than WebRTC; benchmark LAN bandwidth before enabling several
simultaneous operator previews.
