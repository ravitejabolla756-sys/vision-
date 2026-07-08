# VisionGuard AI Authentication

This document defines the current staff-authentication contract for the modular monolith. It is the prerequisite contract for all protected frontend routes and all staff-facing backend APIs.

## Scope

- Human staff authentication only.
- Secure browser session cookies.
- Role and tenant context derived on the backend.
- Refresh-token rotation and logout revocation.

Edge-device authentication is separate and must not reuse the browser session cookies defined here.

## Session Model

- Access token: short-lived JWT in an HTTP-only cookie.
- Refresh token: opaque token in an HTTP-only cookie, stored server-side only as a hash.
- CSRF token: non-HTTP-only cookie used with the `X-CSRF-Token` header for state-changing cookie-authenticated requests.

## Current Endpoints

- `POST /api/v1/auth/register`
- `POST /api/v1/auth/login`
- `GET /api/v1/auth/me`
- `POST /api/v1/auth/refresh`
- `POST /api/v1/auth/logout`

All non-health protected APIs must derive the authenticated user and `organization_id` from this session context rather than from request bodies.

## Cookie Rules

- Access and refresh cookies are `HttpOnly`.
- Cookie security flags are environment-driven.
- CSRF protection uses a double-submit cookie pattern.
- Logout and refresh require a valid CSRF header.

## Refresh Token Storage

- The browser receives an opaque refresh token once.
- The database stores only a salted hash of the refresh secret.
- Refresh rotates the token and revokes the previous token record.
- Logout revokes the current refresh token when present.

## Login And Registration Notes

- Registration currently creates a new organization plus its first owner account.
- The first owner account is marked active immediately for the local MVP workflow.
- User email addresses are unique within an organization, not globally across all organizations.
- If the same email exists in multiple organizations, login requires `organization_slug`.

## Authorization Contract

- Roles currently supported: `owner`, `admin`, `operator`, `viewer`.
- The backend must enforce role checks.
- The frontend may hide controls, but that is not security.
- Every tenant-scoped query must use the server-derived `organization_id`.

## Security Constraints

- Passwords are stored as salted `scrypt` hashes.
- Refresh tokens are stored only as salted hashes.
- Secrets, passwords, and tokens must never be logged.
- Safe error payloads follow `docs/API_CONVENTIONS.md`.

## Audit Coverage

The current auth layer records audit events for:

- owner registration
- login success
- login failure where an organization context is known
- refresh
- logout

## Environment Variables

- `BACKEND_AUTH_SECRET_KEY`
- `BACKEND_ACCESS_TOKEN_TTL_MINUTES`
- `BACKEND_REFRESH_TOKEN_TTL_DAYS`
- `BACKEND_ACCESS_COOKIE_NAME`
- `BACKEND_REFRESH_COOKIE_NAME`
- `BACKEND_CSRF_COOKIE_NAME`
- `BACKEND_CSRF_HEADER_NAME`
- `BACKEND_AUTH_COOKIE_SECURE`
- `BACKEND_AUTH_COOKIE_SAMESITE`
- `BACKEND_AUTH_COOKIE_DOMAIN`
- `BACKEND_AUTH_COOKIE_PATH`
