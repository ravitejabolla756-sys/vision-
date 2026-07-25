# Edge-Only RTSP Ingestion

Task 9 adds secure local camera credentials and bounded RTSP stream ingestion to the VisionGuard Edge Agent. It does not add AI detection, zone evaluation, cloud live streaming, WebRTC, HLS, DVR, frontend live view, backend credential APIs, or database migrations.

## Privacy Boundary

Continuous camera streams remain inside the school network. The cloud stores safe camera metadata, zones, events, media evidence, and health summaries only. RTSP URLs, camera usernames, passwords, ONVIF credentials, connection strings, FFmpeg command lines, and raw stderr must never be sent to the backend or logged.

## Credential Store

Camera credentials are stored locally by cloud camera UUID in a file-backed encrypted store. The store keeps only safe metadata in cleartext:

- camera id
- encrypted-record format version
- key id
- last update timestamp

The encrypted payload contains the scheme, host, port, path, username, password, and transport preference. Records use AES-256-GCM with a per-record random nonce and authenticated additional data bound to the camera id. Writes are atomic and local file permissions are restricted where the operating system exposes portable permission controls.

There is also a test-only in-memory provider. Production does not fall back to plaintext.

## Master Key Handling

The Edge Agent fails closed if secure key material is unavailable.

Supported pilot modes:

- Development/test: set `EDGE_AGENT_CREDENTIAL_MASTER_KEY_B64` to an explicit base64-encoded 32-byte key.
- Linux service: set `EDGE_AGENT_CREDENTIAL_MASTER_KEY_FILE` to a root/service-owned 32-byte key file with no group/other access.
- Windows pilot: use a user-profile-protected credential file path and a locally provisioned key. DPAPI wrapping is the intended next hardening step before broad Windows rollout.

Never commit a key, derive it from the device id, use a hardcoded key, log it, or store plaintext credentials next to encrypted values. Rotate by provisioning a new key id and rewriting records after successful decryption with the previous key.

## CLI Commands

Credential commands:

```bash
visionguard-edge camera-credentials set --camera-id <camera-uuid> --url "<scheme>://<camera-host>/<path>"
visionguard-edge camera-credentials status --camera-id <camera-uuid>
visionguard-edge camera-credentials list
visionguard-edge camera-credentials delete --camera-id <camera-uuid>
visionguard-edge camera-credentials delete --camera-id <camera-uuid> --yes
```

The `set` command rejects embedded URL userinfo. Username and password are prompted interactively, with the password hidden. Noninteractive setup can use explicit username/password environment-variable names or files:

```bash
visionguard-edge camera-credentials set --camera-id <camera-uuid> --url "<scheme>://<camera-host>/<path>" --username-env VG_CAMERA_USER --password-file /run/credentials/camera-password
```

Do not pass passwords directly as command arguments.

Stream commands:

```bash
visionguard-edge camera-test --camera-id <camera-uuid>
visionguard-edge streams
visionguard-edge streams --no-read
visionguard-edge doctor
```

These commands print only safe status, dimensions, codec names, configured yes/no state, and bounded error categories. They do not print hosts, paths, usernames, passwords, decrypted URLs, commands, or raw stderr.

## FFmpeg And FFprobe

The pilot implementation uses `ffprobe` for stream probing and `ffmpeg` for bounded raw frame sampling. The tools must be installed on the Edge machine; the application does not download or install binaries at runtime.

Validated development target: FFmpeg/ffprobe 7.x or newer. Older versions may work but are not claimed as supported until tested.

Configurable settings:

- `EDGE_AGENT_FFMPEG_PATH`
- `EDGE_AGENT_FFPROBE_PATH`
- `EDGE_AGENT_RTSP_TRANSPORT` default `tcp`
- `EDGE_AGENT_RTSP_PROBE_TIMEOUT_SECONDS`
- `EDGE_AGENT_RTSP_READ_TIMEOUT_SECONDS`
- `EDGE_AGENT_RTSP_SAMPLE_FPS`
- `EDGE_AGENT_RTSP_MAX_CONCURRENT_STREAMS`
- `EDGE_AGENT_RTSP_BACKOFF_BASE_SECONDS`
- `EDGE_AGENT_RTSP_BACKOFF_MAX_SECONDS`

Subprocesses are launched with argument lists and `shell=False`. The current FFmpeg command-line interface can expose connection URLs to privileged local process inspection while a process is running. This residual operating-system risk is documented for pilot deployment; restrict Edge host access accordingly.

## Reconnect State Machine

For every active cloud camera assigned to the Edge device:

1. Load safe camera config from the local config cache.
2. Look up local encrypted credentials.
3. Probe the stream.
4. Start a single stream session.
5. Read sampled raw frames into a latest-frame-only buffer.
6. Drop stale frames automatically.
7. Submit safe health.
8. On failure, stop the process and reconnect with exponential backoff plus jitter.
9. Stop sessions for removed, disabled, or unassigned cameras.
10. Shut down child processes cleanly.

The manager enforces a maximum concurrent stream count and marks excess cameras degraded with `stream_limit_exceeded`.

## Health Categories

Health reports use the existing Edge camera-health API and include only safe fields:

- camera id
- edge observed timestamp
- status: online, degraded, offline, or error
- observed sampled FPS when available
- bounded error code and safe summary
- safe metadata without hostnames, URLs, commands, or stderr

Bounded error vocabulary:

- `credentials_missing`
- `authentication_failed`
- `connection_timeout`
- `host_unreachable`
- `stream_not_found`
- `unsupported_codec`
- `decode_failed`
- `process_exited`
- `configuration_invalid`
- `probe_unavailable`
- `process_unavailable`
- `stream_limit_exceeded`

## Local Frame Contract

Frames are local-only internal objects for Task 10. A frame contains:

- camera id
- sequence number
- monotonic and UTC capture timestamps
- width and height
- pixel format
- raw buffer

Frames are not serialized to the cloud, event outbox, metrics outbox, SQLite, or logs.

## Windows Setup

1. Install FFmpeg from a trusted distribution and add the `bin` directory to `PATH`.
2. Provision an explicit development key only on the local Edge machine.
3. Pair the Edge Agent and sync camera config.
4. Add credentials with `visionguard-edge camera-credentials set`.
5. Run `visionguard-edge doctor`.
6. Run `visionguard-edge camera-test --camera-id <camera-uuid>`.

## Ubuntu/Systemd Setup

1. Install FFmpeg from the OS package repository or a vetted pinned package.
2. Create a service user for the Edge Agent.
3. Store a 32-byte master key in a root/service-owned file with mode `0600`.
4. Set `EDGE_AGENT_CREDENTIAL_MASTER_KEY_FILE` for the service.
5. Store the credential file under the service user's config directory.
6. Run `visionguard-edge doctor` before enabling continuous operation.

## Synthetic RTSP Integration Test

The opt-in harness lives at `edge-agent/docker-compose.rtsp-test.yml`. It starts a pinned MediaMTX server and a synthetic FFmpeg publisher on an internal Docker network. It is not part of the cloud Docker Compose stack.

Run it only when Docker and FFmpeg are available:

```bash
docker compose -f edge-agent/docker-compose.rtsp-test.yml up -d
```

Then configure a test camera credential to the internal synthetic stream from the Edge test environment and run `camera-test` / `streams`. Use synthetic/generated video only; never use a real school camera for automated tests.

## Troubleshooting Without Secret Exposure

- Use `visionguard-edge doctor` to check ffmpeg/ffprobe availability, credential-store readiness, identity state, config cache state, and backend reachability.
- Use `camera-credentials status` instead of inspecting the encrypted file.
- Use bounded error codes rather than raw FFmpeg stderr.
- Rotate local credentials if authentication fails repeatedly.
- Confirm the camera is assigned to this Edge device in cloud config before adding credentials.
