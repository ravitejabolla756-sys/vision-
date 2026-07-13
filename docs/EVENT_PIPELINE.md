# Simulated Event And Media Pipeline

This document covers the Task 4 event pipeline. It is intentionally limited to simulated events, event evidence storage, incident review, acknowledgement, resolution, and false-positive feedback.

## Scope

Included:

- Edge-authenticated simulated event ingestion for `person`, `intrusion`, `crowd`, and `boundary_crossing`.
- Idempotent event creation by `edge_device_id` and `edge_event_id`.
- Snapshot and short clip upload coordination through short-lived object-storage URLs.
- Staff event list, detail, acknowledgement, resolution, false-positive feedback, and media access.
- Local Edge Agent durable queue for offline simulated events and retry.
- Audit logs for staff event actions and media access.
- Retention metadata for snapshots and clips.

Excluded in this phase:

- RTSP streaming.
- OpenCV, YOLO, tracking, or real detector integration.
- Frontend event pages.
- Real AI-generated metrics. Anonymous simulated occupancy, entry, and exit metrics are documented separately in `CAMPUS_METRICS.md`.

## Event Types

The first simulated pipeline accepts only these MVP-safe event types:

- `person`
- `intrusion`
- `crowd`
- `boundary_crossing`

Broader event types such as fights, falls, fire, smoke, weapons, and face recognition remain out of scope.

## Edge Ingestion

Edge Agents submit simulated events to:

```text
POST /api/v1/edge/events
```

Authentication uses the scoped Edge device credential issued during pairing. The backend derives `organization_id` and `edge_device_id` from that credential. Request bodies cannot set tenant identity.

The request contains safe metadata only:

- `edge_event_id`
- `camera_id`
- optional `zone_id`
- `event_type`
- `confidence`
- `occurred_at`
- optional `edge_detected_at`
- optional `person_count`
- simulated detection metadata with normalized bounding boxes

The backend rejects raw media bytes, base64 snapshots, RTSP URLs, credentials, tokens, face data, and identity fields.

## Media Upload

Media is uploaded in two steps:

1. Edge Agent requests an upload URL:

```text
POST /api/v1/edge/events/{event_id}/media/uploads
```

2. Edge Agent uploads to object storage, then finalizes:

```text
POST /api/v1/edge/events/{event_id}/media/{media_id}/complete
```

Supported media:

- Snapshot: `image/jpeg`, `image/png`, `image/webp`
- Clip: `video/mp4`

Object keys are partitioned by organization and event. Staff clients never receive raw object credentials; media access is authorized through the backend.

## Staff Incident Review

Staff-facing routes:

```text
GET  /api/v1/events
GET  /api/v1/events/{event_id}
POST /api/v1/events/{event_id}/acknowledge
POST /api/v1/events/{event_id}/resolve
POST /api/v1/events/{event_id}/false-positive
GET  /api/v1/events/{event_id}/media/{media_id}/access
```

Owners, admins, operators, and viewers can read events. Owners, admins, and operators can acknowledge, resolve, or mark false positives. Mutations require CSRF protection for browser sessions.

## Offline Queue

The Edge Agent stores simulated events in a local SQLite outbox when backend or object storage calls fail. Queue entries contain event metadata and local media file paths only. They do not store Edge credentials, RTSP credentials, signed URLs, or media bytes.

Commands:

```text
visionguard-edge simulate-event
visionguard-edge event-queue
visionguard-edge flush-events
```

Retries reuse the stable `edge_event_id`, so backend ingestion remains idempotent.

Duplicate Edge retries return the original event and do not create another notification evaluation job or another `event.created` WebSocket message.

## Alert Evaluation And Notifications

Task 6 adds durable alert evaluation after event commit. When a new event is first stored, the backend creates one `NotificationEvaluation` row in the same PostgreSQL transaction. Rule evaluation and email delivery are handled later by the notification worker, not inside the Edge ingestion HTTP request.

Cooldown suppresses notification delivery only. It never deletes, hides, or rejects the underlying event. Matching, cooldown, in-app notifications, email delivery, and retry behavior are documented in [`ALERTS_NOTIFICATIONS.md`](ALERTS_NOTIFICATIONS.md).

## Retention

Default retention metadata follows `/docs/MVP_SCOPE.md`:

- Snapshots: 60 days.
- Clips: 30 days.
- Event metadata and audit logs: 1 year for pilot operations unless policy changes.

The backend includes retention cleanup service logic for expired uploaded media. A scheduler or worker is intentionally not added in this phase.

## Security Notes

- Continuous streams stay inside the school network.
- Object storage stores only event snapshots and short clips.
- Signed upload and download URLs are short-lived and must not be logged.
- Tenant isolation is enforced by `organization_id` from authenticated staff or Edge device context.
- Event media access is audited.
