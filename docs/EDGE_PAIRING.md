# Edge Device Pairing And Heartbeat

This document describes the Task 2 Edge Agent lifecycle. Camera registration, RTSP processing, AI inference, event ingestion, and media upload are outside this phase.

## Security Model

- An owner or administrator creates a one-time pairing code in the staff API.
- The code expires after `BACKEND_EDGE_PAIRING_CODE_TTL_MINUTES` and can be revoked before use.
- PostgreSQL stores only a scrypt hash of the code secret. The raw code is returned only by the create response.
- Pairing exchanges the code for an opaque `device_id.secret` credential. PostgreSQL stores only its scrypt hash.
- Edge credentials are separate from staff JWT and browser-cookie authentication.
- Rotation replaces the stored hash and increments the credential version, immediately invalidating the prior credential.
- Revocation clears the active credential hash and immediately rejects all future device-authenticated requests.
- Pairing codes, device credentials, hashes, and authorization headers must never be added to logs, audit metadata, tickets, screenshots, or documentation.

## Administrator Flow

1. Sign in as an organization owner or administrator.
2. Create a code with `POST /api/v1/edge-devices/pairing-codes` using the browser session and CSRF token.
3. Transfer the returned code directly to the installer. Do not send it through an untrusted channel.
4. Run the Edge Agent pairing command before the code expires.
5. Confirm the device with `GET /api/v1/edge-devices/{device_id}`.
6. Revoke an unused code with `POST /api/v1/edge-devices/pairing-codes/{pairing_code_id}/revoke`.

Pairing code list responses never contain the raw code. A lost code must be revoked and replaced.

## Edge Agent Commands

Run commands from the installed Python 3.12 environment:

```text
visionguard-edge health
visionguard-edge version
visionguard-edge pair --name "Main Security Server"
visionguard-edge pair --name "Main Security Server" --code-stdin
visionguard-edge status
visionguard-edge heartbeat --once
visionguard-edge run
```

The normal pairing command prompts without echoing the code. `--code-stdin` supports secret-aware process supervisors and avoids putting the code in command-line arguments. `--force` is required to replace an existing local identity and should be used only after the old server-side device has been revoked.

The CLI never prints the permanent credential.

Pairing credentials authenticate the Edge Agent to the cloud. Camera stream credentials are separate local secrets and are documented in [`EDGE_RTSP.md`](EDGE_RTSP.md). Do not copy camera credentials into the Edge identity store or cloud pairing APIs.

## Credential Storage

The identity file is written atomically outside the repository. File permissions are restricted to the current user where the operating system supports POSIX modes.

- Windows: `%LOCALAPPDATA%\VisionGuard\edge-agent\identity.json`
- Linux: `${XDG_CONFIG_HOME:-~/.config}/visionguard/edge-agent/identity.json`

`EDGE_AGENT_IDENTITY_PATH` may override the location for a managed installation. The override must remain outside the source checkout, must not be synchronized to shared storage, and must be readable only by the Edge Agent operating-system account.

## Heartbeat Behavior

- `visionguard-edge run` sends heartbeats at the interval returned by the backend.
- The backend records its own UTC receive time as authoritative.
- Safe heartbeat metadata is limited to agent version, platform, hostname, uptime, queue depth, and health state.
- Temporary network and server failures use bounded exponential backoff with jitter.
- Authentication failures stop retrying and require administrator action.
- A paired device is `offline` until its first heartbeat. A recent healthy heartbeat is `online`; a recent degraded heartbeat is `degraded`; a stale heartbeat is `offline`; a revoked device is `revoked`.
- The stale threshold is controlled by `BACKEND_EDGE_OFFLINE_THRESHOLD_SECONDS`.

## Rotation, Revocation, And Re-Pairing

Credential rotation returns a new credential exactly once through the administrator API. The current Edge Agent CLI does not accept administrator-initiated rotation credentials; for local replacement, revoke the old device, remove the protected identity through an approved operational process, create a new pairing code, and pair again with `--force`.

Do not delete the server-side Edge device record. Revocation preserves audit history.

## Troubleshooting

- `This Edge Agent is not paired`: create a pairing code and run `visionguard-edge pair`.
- `already paired`: verify and revoke the existing server-side device before using `--force`.
- `pairing code has expired`: create a new code; expired codes cannot be renewed.
- `credential was rejected`: the device was revoked, rotated, or its identity file is invalid. Stop the service and re-pair through an administrator.
- repeated temporary backend errors: verify `EDGE_AGENT_CLOUD_API_URL`, network routing, TLS trust, and backend health.
- device remains offline: run `visionguard-edge heartbeat --once`, then inspect only redacted application logs.
