# Frontend Integration

Task 8 connects the Next.js application to the existing VisionGuard backend. The backend remains the source of truth for authentication, authorization, tenant isolation, event lifecycle, media access, notifications, and metrics.

## Environment Variables

Only non-secret frontend values are supported:

- `NEXT_PUBLIC_API_BASE_URL`: backend HTTP origin, for example `http://localhost:8000`.
- `BACKEND_INTERNAL_API_BASE_URL`: server-only backend HTTP origin for Next.js server components. In Docker Compose this is `http://backend:8000`; native development can use `http://localhost:8000`.
- `NEXT_PUBLIC_WS_URL`: optional explicit WebSocket URL. If omitted, the frontend derives `/api/v1/ws/events` from `NEXT_PUBLIC_API_BASE_URL`.
- `NEXT_PUBLIC_APP_ENV`: optional display/runtime environment label.

Only `NEXT_PUBLIC_*` values are exposed to browser code. `BACKEND_INTERNAL_API_BASE_URL` is intentionally server-only and must not contain credentials. Frontend environment variables must never contain database URLs, Redis URLs, S3 or MinIO secret keys, Resend keys, webhook secrets, Edge credentials, RTSP credentials, or JWT signing keys.

## Auth And Session Bootstrap

Protected routes use the backend browser-session cookies and server-side `GET /api/v1/auth/me` check before rendering. Anonymous users are redirected to `/login`; private operational data is not rendered until the backend session is known.

Browser API calls use `credentials: "include"`. On `401`, the API client attempts `POST /api/v1/auth/refresh` once with the CSRF header, then redirects to `/login` with a safe `returnTo` path if the session is still invalid.

## CSRF Handling

State-changing browser requests use the backend double-submit CSRF contract:

- Cookie: `visionguard_csrf`
- Header: `X-CSRF-Token`

The API client centralizes CSRF header attachment. Components should call named methods from `visionguardApi` rather than constructing protected requests directly.

## API Client And Query Keys

`frontend/src/lib/api-client.ts` parses the documented API envelopes, sends cookies, supports `AbortSignal`, applies bounded timeouts, and converts backend errors into safe UI messages.

`frontend/src/lib/visionguard-api.ts` provides typed endpoint functions for auth, organization, staff, invitations, Edge devices, cameras, zones, events, media access, alert rules, notifications, and anonymous metrics.

`frontend/src/lib/query-keys.ts` documents the cache and invalidation key names used by the current lightweight data controller. The project does not currently include TanStack Query.

## WebSocket Reconnect And Resync

The frontend WebSocket client connects to `WS /api/v1/ws/events` only after a protected page has an authenticated backend session. It does not put credentials in the query string.

Handled messages:

- `connection.ready`
- `system.heartbeat`
- `event.created`
- `event.updated`
- `event.media_updated`
- `notification.created`
- `notification.updated`
- `metric.updated`

`connection.ready` and heartbeat messages with `resync_required=true` trigger a REST reload. Event, notification, and metric messages also trigger REST reload because REST remains authoritative. Reconnect uses bounded exponential backoff with jitter and stops after logout/component cleanup.

## Media Access

Event list responses show only safe media metadata. Signed media access is requested only when a staff user opens a specific media item. Signed URLs are held in component state only and are not stored in localStorage, sessionStorage, logs, query strings, or docs.

## Supported Pages

- `/dashboard`
- `/events`
- `/cameras`
- `/edge-devices`
- `/staff`
- `/alert-rules`
- `/notifications`
- `/metrics`
- `/organization`
- `/profile`
- `/invitations/accept`

These pages use real backend APIs. Empty states are shown when the backend returns no data.

## Role Behaviour

- `owner` and `admin`: management actions for organization, staff, invitations, Edge devices, cameras, zones, and alert rules.
- `operator`: event response actions where the backend permits them.
- `viewer`: read-only operational view.

The UI hides or disables unauthorized actions for usability, but backend `403` responses remain authoritative.

## Error And Offline States

The dashboard displays loading, empty, API error, read-only, and WebSocket connection states. Backend `401` routes users back to login; backend `403` is shown as a permission error. Offline or failed requests display safe client-facing messages without dumping raw response bodies.

## Unsupported Features

Task 8 does not implement RTSP ingestion, camera passwords, OpenCV, OpenVINO, YOLO, tracking, real AI detection, live cloud video, WhatsApp, SMS, billing, subscriptions, native mobile apps, or production deployment.

## Local Development And Smoke

Start the stack:

```bash
docker compose up -d --build
```

Open:

```text
http://localhost:3000
```

Recommended smoke path:

1. Register or sign in as an owner.
2. Load `/dashboard`.
3. Confirm organization, Edge, camera, event, notification, and metric sections use backend data.
4. Create an Edge pairing code and pair an Edge Agent.
5. Register a camera and add a normalized zone.
6. Submit a simulated event through the existing Edge Agent command.
7. Confirm the event appears, open media on demand, then acknowledge and resolve it.
8. Confirm personal notifications and anonymous metrics load from the backend.
9. Sign in as a viewer and confirm management actions are unavailable while backend authorization remains enforced.
