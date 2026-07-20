# VisionGuard AI Frontend Authentication

This document defines how the Next.js application integrates with the backend authentication contract.

## Route Classes

Public routes:

- `/`
- `/login`
- `/signup`
- `/unauthorized`

Protected routes:

- `/dashboard`
- `/profile`
- `/events`
- `/cameras`
- `/edge-devices`
- `/staff`
- `/alert-rules`
- `/notifications`
- `/metrics`
- `/organization`

Protected routes must verify the backend session on the server side before rendering.

## Session Loading

- The frontend forwards incoming browser cookies to `GET /api/v1/auth/me`.
- If `/auth/me` fails, the protected page redirects to `/login`.
- The browser is not the source of truth for role or tenant identity.

## Browser API Behaviour

- Browser fetches include credentials.
- On a `401`, the client may call `POST /api/v1/auth/refresh` once and retry the original request.
- State-changing browser requests include `X-CSRF-Token` from the CSRF cookie.

## Navigation Behaviour

- Anonymous users see public navigation only.
- Authenticated users see protected navigation and logout.
- Role-aware control hiding is allowed for usability, but backend authorization remains mandatory.

## Sensitive Data Rules

- Do not place session or CSRF tokens in URLs.
- Do not store credentials in `localStorage` or `sessionStorage`.
- Do not log passwords or tokens from form submissions.

## Current UI Scope

- Login form wired to backend auth.
- Signup form wired to backend owner registration.
- Invitation acceptance wired to backend invitation acceptance.
- Protected operations dashboard wired to organization, staff, Edge device, camera, event, notification, alert-rule, and anonymous metrics APIs.
- Protected profile page.
- Logout action backed by the backend cookie session.
- Authenticated WebSocket connection backed by server cookies, with REST resync after reconnect.
