# Real-Time Event Delivery

This document describes the Task 5 WebSocket delivery layer. PostgreSQL and the REST event APIs remain the source of truth. Redis Pub/Sub is used only for multi-process fan-out, not durable event history.

## WebSocket URL

```text
WS /api/v1/ws/events
```

The `/api/v1` prefix comes from `BACKEND_API_V1_PREFIX`.

## Authentication

The WebSocket uses the existing staff browser session cookie. Clients must not put access tokens, refresh tokens, API keys, Edge credentials, or any other credential in the URL query string.

All active staff roles may connect:

- `owner`
- `admin`
- `operator`
- `viewer`

The server derives `organization_id` from the authenticated staff session. Clients cannot select or subscribe to another organization.

Authentication is revalidated periodically. If the user is deactivated, the session is revoked, or `session_version` changes, the socket is closed.

## Origin Requirements

The `Origin` header must match `BACKEND_WEBSOCKET_ORIGINS`. If that setting is not provided, the backend uses the configured CORS origins and `NEXT_PUBLIC_APP_URL`.

Production must not use wildcard origins. A wildcard is accepted only in `development` or `test`.

## Message Envelope

Every server message uses protocol version `1`:

```json
{
  "version": 1,
  "message_id": "uuid",
  "type": "event.created",
  "occurred_at": "2026-07-13T10:15:30Z",
  "payload": {}
}
```

All timestamps are server-generated UTC ISO-8601 timestamps.

## Message Types

### `connection.ready`

Sent immediately after authentication and connection acceptance.

Payload:

- `user_id`
- `organization_id`
- `protocol_version`
- `resync_required: true`
- `resync_endpoint`

### `system.heartbeat`

Sent periodically while the socket remains healthy.

Payload:

- `resync_required`

### `event.created`

Published after a new Edge event commits successfully.

Payload includes only safe dashboard summary fields:

- event id, type, status, severity
- camera id and safe camera name
- optional zone id
- confidence and person count
- detected and created timestamps
- media availability summary

Duplicate idempotent Edge retries do not emit another `event.created`.

### `event.updated`

Published after a successful committed lifecycle transition:

- acknowledge
- resolve
- false-positive

Payload:

- event id
- previous status
- new status
- action
- actor user id
- action timestamp
- latest safe event summary

Lifecycle mutations still use REST endpoints with CSRF protection.

### `event.media_updated`

Published only after media upload completion succeeds.

Payload:

- event id
- media id
- media type
- upload status
- safe content type and size metadata
- upload completion timestamp

No object keys, bucket names, signed URLs, raw media, or base64 media are included.

### `notification.created`

Published after the notification worker creates a personal in-app notification.

This message is user-scoped. Only WebSocket connections for the intended `recipient_user_id` receive it.

Payload:

- notification id
- event id
- alert rule id
- safe title and body
- event type
- severity
- created timestamp
- read state

No recipient email address, provider metadata, media URL, or recipient list is included.

### `notification.updated`

Published after the recipient marks one notification read or marks all notifications read.

This message is user-scoped and uses the same safe notification payload as `notification.created`.

### `metric.updated`

Published after a new anonymous metric bucket commits successfully.

Payload:

- camera id
- optional zone id
- metric type
- bucket start and duration
- anonymous aggregate value fields
- sample count
- received timestamp

Duplicate Edge retries do not emit another `metric.updated`. Metric messages never include names, student identifiers, tracking identifiers, bounding boxes, raw frames, RTSP URLs, credentials, or media URLs.

## Client-To-Server Messages

The WebSocket is server-to-client. The server accepts only harmless protocol messages such as:

```json
{ "type": "client.pong" }
```

Unknown client messages are ignored. Lifecycle changes must continue using REST.

## Redis Architecture

Each backend process creates one Redis pattern subscriber for organization-scoped event channels:

```text
{BACKEND_REALTIME_REDIS_CHANNEL_NAMESPACE}:{organization_id}
```

REST event handlers publish versioned JSON messages after database commits. The local process-level subscriber validates each message schema and fans it out to in-process WebSocket connections for that organization only.

Notification messages reuse the same Redis channel namespace but include a user scope envelope. The backend fans those messages out only to connections for the intended user inside the authenticated organization.

There is no in-memory production fallback that pretends to support multiple backend instances.

## Connection Management

The backend tracks connections by organization and user. Each connection has a bounded queue. If a client remains slow and its queue fills, the server closes that connection rather than allowing unbounded memory growth.

Configured limits:

- `BACKEND_REALTIME_MAX_CONNECTIONS_PER_USER`
- `BACKEND_REALTIME_CONNECTION_QUEUE_SIZE`
- `BACKEND_REALTIME_HEARTBEAT_INTERVAL_SECONDS`
- `BACKEND_REALTIME_AUTH_REVALIDATION_INTERVAL_SECONDS`

## Close Codes

- `1008`: authentication, authorization, origin, or policy failure.
- `1013`: realtime broker unavailable or persistent backpressure.
- `1001`: application shutdown.

## Reconnect And Resynchronization

WebSocket delivery is not durable history. Clients must:

1. Fetch current event state through `GET /api/v1/events`.
2. Open `WS /api/v1/ws/events`.
3. On `connection.ready`, perform REST resynchronization again.
4. Apply subsequent WebSocket updates.
5. Repeat REST resynchronization after every reconnect or detected gap.

## Failure Behaviour

If Redis is unavailable:

- REST event creation and lifecycle APIs continue to use PostgreSQL.
- Publication failures are logged with sanitized structured messages.
- WebSocket connections are rejected or closed with `1013`.
- Readiness continues to report Redis health through `/api/v1/readiness`.

## Security Exclusions

Realtime messages must never include:

- password hashes
- token hashes
- cookies
- authorization headers
- Edge credentials
- RTSP URLs
- camera credentials
- object-storage credentials
- object keys
- signed upload URLs
- signed access URLs
- raw media
- base64 media
- facial or identity metadata
- recipient email addresses
- provider API keys
- webhook signatures
- complete email bodies
- student identifiers
- tracking identifiers
- bounding boxes
- raw metric request bodies

## Browser Example

```ts
const socket = new WebSocket(`${backendWsBaseUrl}/api/v1/ws/events`);

socket.addEventListener("message", (event) => {
  const message = JSON.parse(event.data);
  if (message.type === "connection.ready" && message.payload.resync_required) {
    void fetch("/api/v1/events", { credentials: "include" });
  }
});
```

Browser cookies are sent by the browser for the backend origin. Do not place credentials in the WebSocket URL.
