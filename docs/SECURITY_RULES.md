# VisionGuard AI Security Rules

VisionGuard AI processes school surveillance data. Security and privacy requirements are product requirements, not optional hardening work.

## Authentication Rules

- Require authenticated access for all application APIs except health checks and explicitly public setup endpoints.
- Store passwords only with a strong password hashing algorithm.
- Use secure session or token lifetimes with renewal and revocation support.
- Protect privileged flows with additional verification when appropriate.
- Edge Agents must authenticate with scoped credentials issued during pairing.
- Disable or rotate credentials immediately when a staff account or Edge Agent is revoked.

## Authorization Rules

- Enforce authorization on the backend for every request.
- Use role-based access control for administrators, operators, viewers, and technical installers.
- Never rely on frontend route guards as the only authorization layer.
- Scope every tenant resource by `organization_id`.
- Use server-derived organization context, not request-body `organization_id`.
- Return `404 Not Found` or `403 Forbidden` consistently without leaking cross-tenant resource existence.

## Camera-Credential Handling

- Never hardcode RTSP usernames, passwords, or URLs.
- Never log RTSP credentials.
- Never return RTSP credentials from staff-facing APIs.
- Prefer keeping RTSP credentials on the Edge Agent inside the school network.
- If any camera credential must be stored centrally, it must be encrypted with managed keys and access must be audited.
- Redact credentials from exception messages, traces, analytics, and support exports.

## Media-Access Controls

- Continuous camera streams must remain inside the school network.
- Store only event snapshots and short clips in object storage.
- Media object keys must be tenant-partitioned.
- Access to media requires backend authorization.
- Signed URLs must be short-lived and must not be logged.
- Deletion must follow the retention rules in `/docs/MVP_SCOPE.md`.

## Input Validation

- Validate all request bodies with typed schemas.
- Validate UUIDs, enums, pagination values, timestamps, role names, event types, and notification channels.
- Validate normalized zone coordinates are between 0 and 1.
- Reject unsupported event types in the first MVP.
- Sanitize user-visible strings to prevent injection and cross-site scripting.
- Apply size limits to uploads and JSON bodies.

## Audit Logging

Audit logs are required for:

- Login success and failure where useful for security monitoring.
- Logout and session revocation.
- Staff invitation, role change, deactivation, and deletion.
- Edge Agent pairing, credential rotation, and revocation.
- Camera creation, update, disablement, and deletion.
- Zone and alert-rule changes.
- Event acknowledgement and false-positive feedback.
- Notification setting changes.
- Media deletion and retention jobs.

Audit logs must include:

- `organization_id`.
- Actor type and actor id where available.
- Action.
- Target resource type and id.
- UTC timestamp.
- Request id or correlation id.
- Safe metadata only.

Audit logs must not include passwords, tokens, RTSP credentials, signed URLs, or raw media.

## Secret Management

- Keep secrets in environment variables, local secret stores, or managed secret services.
- Do not commit `.env` files with real values.
- Document required environment variables with safe examples.
- Rotate secrets after suspected exposure.
- Never print secrets during startup validation.
- Provider API keys for email, WhatsApp, object storage, database, and Redis must be server-side only.

## Edge-Device Authentication

- Pair Edge Agents through an explicit pairing flow.
- Pairing tokens must be single-use, short-lived, and scoped to one organization.
- Edge Agent credentials must be unique per device.
- Heartbeat and event ingestion must verify device status and organization ownership.
- Revoked devices cannot send heartbeat, upload media, or ingest events.
- Replay protection must use timestamps, request ids, signatures, or idempotency keys as appropriate.

## Privacy Requirements For School Surveillance Data

- Collect the minimum media needed to investigate an event.
- Do not implement face recognition in the first MVP.
- Do not use event media for model training without explicit written approval and a separate data-processing agreement.
- Restrict media and event access by role.
- Retain media only for documented retention windows.
- Support administrator-controlled deletion where policy allows.
- Avoid exposing student identities in notification text unless explicitly required and legally approved.
- Never store model weights, artifact URLs, credentials, raw tensors, or continuous video in the model registry.
- Model approval, assignment, rollback, revocation, evaluation evidence, and operator feedback must be tenant-scoped and audited.
- Shadow model outputs must never enter the live event or notification path.
- Operator model feedback must not collect names, faces, licence plates, or other identity data.
- Automatic retraining from event media or operator feedback requires separate written approval and a data-processing agreement.
- Keep operational logs free of raw surveillance media and sensitive personal data.
- Pilot metrics must include only live tenant events and recorded health, heartbeat, action, audit, and feedback evidence.
- Demo and test events must not enter customer pilot metrics, founder metrics, live notifications, or production model-feedback aggregates.
- Approved Demo videos remain local to the Edge Agent and require a documented licence, approval reference, and matching SHA-256.
- Demo reset may archive only events linked to the selected tenant-scoped Demo session and must be audited.
- Founder metrics are disabled by default, explicitly allowlisted, unlinked from customer navigation, and return `404` to unauthorized callers.
- Missed-event feedback must reject identity, face, person-id, and licence-plate fields.
- NVIDIA metadata IPC must remain on loopback, exchange no frame bytes or RTSP
  credentials, use bounded timeouts, and reject endpoint userinfo or remote hosts.
- DeepStream, TensorRT, TAO, dataset, training, and evaluation artifacts remain
  local, integrity controlled, outside PostgreSQL, and ignored by Git.
- Future Copilot providers receive data only through authenticated,
  permission-aware, allowlisted Vision OS tools; they cannot query the database
  directly or grant themselves tool access through prompt content.
- Generative-provider keys never reach the browser. Selected-event media analysis
  is disabled by default, explicit, minimal, tenant-authorized, and audited.
- Continuous video, background footage, credentials, biometric identifiers, and
  licence-plate extraction are prohibited from Copilot requests.

## Notification Security

- Email and WhatsApp notifications must include only the minimum necessary event details.
- WhatsApp is disabled unless enabled by feature flag and organization configuration.
- Notification delivery logs must store provider status and safe identifiers, not message secrets.
- Links in notifications must require authentication unless they are short-lived, scoped, and explicitly approved.

## Incident Response Baseline

- Treat leaked credentials, cross-tenant access, unauthorized media access, and audit-log tampering as high-severity incidents.
- Preserve relevant audit logs during investigation.
- Rotate affected credentials promptly.
- Document root cause and remediation before closing the incident.

## V2 Video Management And Investigation Security

- Rolling recordings remain Edge-local by default and use OS-level least privilege and
  approved encryption-at-rest controls.
- Cloud segment catalogs contain safe identifiers, time ranges, sizes, checksums,
  lifecycle status and expiry only; Edge paths are prohibited.
- Remote playback must use an authenticated, short-lived, outbound-only session. Never
  expose camera RTSP ports publicly.
- External evidence links are expiring, revocable, rate-limited and audited. Persist
  only a digest of the bearer token.
- Search results must reference stored playable evidence. Natural-language output may
  propose structured filters but cannot manufacture results.
- Cross-camera biometric or identity matching, face recognition and licence-plate
  recognition remain prohibited.
- Incident severity must not be derived from detector confidence alone.
- Runtime telemetry contains safe aggregate measurements only and rejects credentials,
  URLs, frames and tensors.
- V2 tables are tenant-scoped. Future services must verify that every site, camera,
  zone, event, clip, search result and user reference belongs to the authenticated
  organization before reading or writing it.