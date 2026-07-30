# VisionGuard AI API Conventions

All API changes must follow this document unless a new versioned convention document supersedes it.

## URL Conventions

- All public backend APIs use the `/api/v1` prefix.
- Resource names use plural kebab-case or simple plural nouns.
- UUID path parameters use descriptive names.
- Avoid action-heavy routes except for explicit commands that do not map cleanly to CRUD.

Examples:

```text
GET    /api/v1/organizations/current
GET    /api/v1/staff
POST   /api/v1/staff/invitations
GET    /api/v1/edge-devices
POST   /api/v1/edge-devices/pair
POST   /api/v1/edge-devices/{edge_device_id}/heartbeat
GET    /api/v1/cameras
POST   /api/v1/cameras
GET    /api/v1/cameras/{camera_id}
PATCH  /api/v1/cameras/{camera_id}
GET    /api/v1/events
POST   /api/v1/events/ingest
POST   /api/v1/events/{event_id}/acknowledge
POST   /api/v1/events/{event_id}/feedback
GET    /api/v1/notifications
GET    /api/v1/audit-logs
GET    /api/v1/analytics/summary
POST   /api/v1/edge/metrics
GET    /api/v1/metrics/current
GET    /api/v1/metrics/summary
GET    /api/v1/metrics/timeseries
GET    /api/v1/metrics/breakdown
GET    /api/v1/model-registry/models
POST   /api/v1/model-registry/models
POST   /api/v1/model-registry/models/{model_id}/transitions
GET    /api/v1/model-registry/assignments
POST   /api/v1/model-registry/assignments
POST   /api/v1/model-registry/assignments/{assignment_id}/rollback
GET    /api/v1/model-registry/dashboard
POST   /api/v1/edge/model-performance

GET    /api/v1/pilot/workspace
PUT    /api/v1/pilot/workspace
GET    /api/v1/pilot/dashboard
GET    /api/v1/pilot/report
GET    /api/v1/pilot/report.csv
GET    /api/v1/pilot/onboarding
POST   /api/v1/pilot/onboarding/attest
POST   /api/v1/pilot/missed-event-feedback
POST   /api/v1/pilot/demo-sessions
GET    /api/v1/pilot/demo
POST   /api/v1/edge/demo-sessions/{demo_session_id}/events
GET    /api/v1/internal/founder-metrics
```

## Reserved Phase 18 Copilot Routes

The following route shapes are planned only; Gate 17.5A does not implement or
expose them:

```text
POST   /api/v1/copilot/queries
GET    /api/v1/copilot/queries/{query_id}
POST   /api/v1/events/{event_id}/copilot-explanations
```

The existing `/api/v1/events/{event_id}/copilot-summary` route is a legacy,
opt-in Ollama advisory endpoint; it is not a permission-aware V2 query API.

Future Copilot routes must derive organization and role from authenticated
context, call allowlisted Vision OS tools rather than a database from the model,
return sources/time ranges/provider metadata, rate-limit requests, and audit
authorized event-media disclosure. Numerical values must come from validated
Vision OS tool results.
## Standard Success Response

Use a consistent envelope for JSON responses:

```json
{
  "data": {},
  "meta": {
    "request_id": "req_01JABCDEF1234567890"
  }
}
```

For list responses:

```json
{
  "data": [],
  "pagination": {
    "limit": 50,
    "next_cursor": "opaque-cursor-or-null",
    "has_more": false
  },
  "meta": {
    "request_id": "req_01JABCDEF1234567890"
  }
}
```

## Standard Error Response

Errors use safe client-facing messages:

```json
{
  "error": {
    "code": "camera_not_found",
    "message": "Camera was not found.",
    "details": {},
    "request_id": "req_01JABCDEF1234567890"
  }
}
```

Rules:

- `message` must not expose secrets, stack traces, SQL errors, provider tokens, or RTSP credentials.
- `code` must be stable enough for frontend handling.
- Validation errors should identify fields without leaking protected state.

## HTTP Status Codes

- `200 OK`: successful read or update.
- `201 Created`: resource created.
- `202 Accepted`: asynchronous job accepted.
- `204 No Content`: successful delete or empty command result.
- `400 Bad Request`: malformed request or invalid state transition.
- `401 Unauthorized`: missing or invalid authentication.
- `403 Forbidden`: authenticated but not permitted.
- `404 Not Found`: resource does not exist or is not visible to the tenant.
- `409 Conflict`: duplicate, idempotency conflict, or version conflict.
- `422 Unprocessable Entity`: validation failed.
- `429 Too Many Requests`: rate limit exceeded.
- `500 Internal Server Error`: unexpected server error.

## Pagination

- Default pagination should use cursor-based pagination for mutable lists.
- Default `limit` is 50.
- Maximum `limit` is 100 unless a route documents a smaller maximum.
- Event and audit-log lists must sort by UTC timestamp descending by default.
- Cursors must be opaque to clients.

## Authentication

- Browser clients authenticate using the selected secure session or token strategy approved by the backend architecture.
- Edge Agents authenticate with scoped device credentials issued during pairing.
- Every authenticated request receives a server-derived identity context.
- User-controlled request bodies must not be trusted for `organization_id`.

## Organization Isolation

- Tenant isolation is mandatory.
- For staff-facing APIs, `organization_id` comes from the authenticated staff membership.
- For Edge Agent APIs, `organization_id` comes from the paired Edge Agent record.
- Queries for tenant-scoped resources must filter by `organization_id`.
- `404 Not Found` is preferred over revealing that another organization's resource exists.

## Date And Timestamp Formats

- Store UTC internally.
- API timestamps use ISO 8601 with `Z`, for example `2026-07-06T10:15:30Z`.
- API date-only fields use `YYYY-MM-DD`.
- Clients may display local time, but must keep API payloads in UTC unless a route explicitly accepts a timezone.
- Do not accept ambiguous local timestamps without timezone context.

## Idempotency

Idempotency is required for:

- Edge event ingestion.
- Media upload finalization.
- Notification-triggering commands.
- Retryable create operations where duplicate side effects are harmful.

Rules:

- Clients send `Idempotency-Key` for supported POST routes.
- Edge Agent event ingestion must include a stable event id or idempotency key.
- Backend stores idempotency outcomes long enough to cover retry windows.
- Retried requests with the same key and same payload return the original result.
- Retried requests with the same key and different payload return `409 Conflict`.

## WebSockets

- WebSocket endpoints must authenticate during connection setup.
- Subscriptions are tenant-scoped by the server.
- Clients cannot subscribe to arbitrary `organization_id` values.
- WebSocket messages should include stable event names and versioned payloads.
- Sensitive media URLs must not be broadcast unless access has been authorized and URLs are short-lived.

## Vision OS V2 Contract Lifecycle

Gate 1 reserves, but does not expose, future route families for site hierarchy,
recording policies and segment catalogs, clips/share links, search jobs, monitoring
agents, incidents/evidence and runtime telemetry. Reserved shapes and OpenAPI examples
are documented in `VISION_OS_V2_CONTRACTS.md`.

A route may be added to the application router only when its service implements:

- authenticated tenant derivation and cross-tenant not-found behavior
- typed input bounds and safe error responses
- ownership validation for every referenced resource
- audit and idempotency requirements for its writes
- retention and authorization rules for any media
- contract and tenant-isolation tests

`organization_id`, `edge_device_id`, RTSP details, credentials, raw frames and raw
tensors are never accepted from V2 request bodies when they can be derived from
authentication or are prohibited entirely.