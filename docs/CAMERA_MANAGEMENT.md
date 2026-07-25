# Camera Registration And Health Monitoring

This document describes cloud camera management. The cloud still excludes RTSP credentials, ONVIF discovery, video streaming, AI detection, events, media capture, alert rules, notifications, analytics, and frontend camera pages from this contract. Edge-only RTSP ingestion is documented separately in [`EDGE_RTSP.md`](EDGE_RTSP.md).

## Cloud Camera Metadata

The backend stores only safe camera configuration:

- Camera UUID and organization ownership.
- Assigned paired Edge device.
- Camera name and human-readable location.
- Optional manufacturer, model, and safe serial fingerprint.
- Enabled, disabled, and soft-deactivation state.
- Current sanitized health summary.
- Normalized zones.

The backend must not accept, store, return, or log RTSP URLs, usernames, passwords, ONVIF credentials, authorization headers, full local connection strings, or video streams.

Actual RTSP connection details are configured only on the Edge Agent through the encrypted local credential store documented in [`EDGE_RTSP.md`](EDGE_RTSP.md).

## Registration Rules

- Owner and admin users can create, update, deactivate, reactivate, and assign cameras.
- Operator and viewer users can read camera metadata and health.
- Each camera belongs to exactly one `organization_id`.
- Cameras can be assigned only to a non-revoked paired Edge device in the same organization.
- Camera names are unique within an organization while active.
- Deactivation is soft; cameras are not hard-deleted by the application API.
- Server receipt time is authoritative for health status updates.

## Zone Coordinate Format

Zones use normalized image coordinates between `0` and `1`, not geographic coordinates.

```json
{
  "name": "Main Gate Restricted Area",
  "zone_type": "restricted",
  "normalized_polygon": [
    { "x": 0.25, "y": 0.4 },
    { "x": 0.75, "y": 0.4 },
    { "x": 0.7, "y": 0.85 },
    { "x": 0.3, "y": 0.85 }
  ]
}
```

Validation rejects malformed points, NaN or infinity, coordinates outside `0..1`, fewer than three points, more than twenty points, duplicate adjacent points, zero-area polygons, and self-intersecting polygons.

## Supported Zone Types

- `restricted`
- `crowd`
- `entry_exit`
- `generic`

Alert thresholds and detection logic are intentionally not part of this task.

## Edge Configuration Sync

The Edge Agent fetches safe configuration from:

```text
GET /api/v1/edge/config
```

The endpoint uses Edge-device bearer authentication and returns only configuration assigned to that device. The response includes the device configuration revision, heartbeat settings, assigned enabled cameras, enabled zones, normalized polygons, zone types, and server timestamp.

The response never includes RTSP URLs, usernames, passwords, ONVIF credentials, authorization headers, or unrelated organization data.

Assigned camera and zone changes increment the Edge device `config_revision`. Edge Agents can poll with `since_version`; unchanged configuration returns an empty camera list with `unchanged: true`.

## Camera Health Report Format

The Edge Agent submits bounded batches to:

```text
POST /api/v1/edge/cameras/health
```

Each report includes a stable report UUID, camera UUID, status, optional Edge-observed timestamp, optional FPS, optional latency, optional packet-loss percentage, sanitized error code, sanitized error summary, and safe metadata.

RTSP-derived health reports must use bounded safe error categories and must not include hostnames, connection strings, command lines, usernames, passwords, or raw FFmpeg stderr.

Reports are accepted only for cameras assigned to the authenticated Edge device. Duplicate report IDs are handled idempotently.

## Status Meanings

- `pending`: registered but no current health report has been received.
- `online`: recent report indicates the camera is healthy.
- `degraded`: recent report indicates partial impairment.
- `offline`: no recent health report or an explicit offline report.
- `error`: recent report indicates a sanitized camera error.
- `disabled`: camera is disabled or soft-deactivated.

Disabled cameras always report `disabled` regardless of older telemetry.

## Offline Threshold Behavior

The backend calculates stale camera status at query time using:

- `BACKEND_CAMERA_HEALTH_EXPECTED_INTERVAL_SECONDS`
- `BACKEND_CAMERA_OFFLINE_THRESHOLD_SECONDS`
- `BACKEND_CAMERA_HEALTH_MAX_BATCH_SIZE`
- `BACKEND_CAMERA_HEALTH_HISTORY_LIMIT`

No scheduler is required for Task 3. If the latest health report is older than the offline threshold, camera list/detail/health responses report the camera as `offline`.

## Edge Agent Cache

The Edge Agent stores non-secret configuration atomically:

- Windows: `%LOCALAPPDATA%\VisionGuard\edge-agent\config.json`
- Linux: `${XDG_CONFIG_HOME:-~/.config}/visionguard/edge-agent/config.json`

The cache never duplicates the device credential and never stores RTSP or camera credentials.

## Troubleshooting

- `EDGE_CREDENTIAL_INVALID`: re-pair the device after checking revocation or credential rotation.
- Camera missing from Edge config: confirm the camera is enabled, assigned to that Edge device, and not deactivated.
- Health report rejected: confirm the camera belongs to the authenticated Edge device.
- Camera remains offline: verify the Edge Agent is submitting health within `BACKEND_CAMERA_OFFLINE_THRESHOLD_SECONDS`.
