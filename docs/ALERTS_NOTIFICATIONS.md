# Alert Rules And Notifications

Task 6 adds tenant-isolated alert rules, durable notification evaluation, personal in-app notifications, and queued transactional email delivery.

## Rule Model

Each alert rule belongs to one organization and one supported event type:

- `person`
- `intrusion`
- `boundary_crossing`
- `crowd`

Rules may define optional minimum severity, optional minimum confidence, enabled state, cooldown seconds, camera scope, zone scope, recipients, and channels.

Camera scope is all cameras when no camera IDs are configured. Zone scope is all zones when no zone IDs are configured. Recipient IDs must be active staff users in the same organization.

Supported channels in Task 6:

- `in_app`
- `email`

WhatsApp, SMS, mobile push, and additional channels are not implemented.

## Matching Semantics

The notification worker evaluates new events after the event has committed. A rule matches when:

- rule organization equals event organization
- rule is enabled
- event type matches
- event confidence is at least the configured minimum when present
- event severity is at least the configured minimum when present
- event camera is within the selected camera scope when restricted
- event zone is within the selected zone scope when restricted

Rule changes do not retroactively alert on old events. Event lifecycle changes do not create a second new-event alert.

## Durable Evaluation Architecture

Edge ingestion stores the event and one `NotificationEvaluation` row in the same database transaction. The HTTP request does not evaluate rules or call email providers.

The notification worker claims due evaluation rows with database locking, evaluates current rules, creates personal notifications and delivery rows idempotently, and marks the evaluation completed. Abandoned leases become eligible for retry.

## Cooldown And Deduplication

Cooldown suppresses notification delivery, not event storage. Every event remains in PostgreSQL.

Cooldown keys include organization, alert rule, recipient, channel, event type, camera, and zone when present. Redis is used for fast atomic cooldown checks. If Redis is unavailable, the worker falls back to PostgreSQL delivery history.

Database uniqueness prevents duplicate notifications and duplicate delivery records for the same event/rule/recipient/channel. Suppressed cooldown decisions are recorded in `notification_suppressions` with safe metadata only.

## In-App Notification API

Staff users can access only their own notifications:

- `GET /api/v1/notifications`
- `GET /api/v1/notifications/unread-count`
- `GET /api/v1/notifications/{notification_id}`
- `POST /api/v1/notifications/{notification_id}/read`
- `POST /api/v1/notifications/read-all`

Read mutations require CSRF protection. Responses include safe event summaries and never include media URLs, provider secrets, raw HTML, or recipient lists.

Owner/admin troubleshooting:

- `GET /api/v1/notification-deliveries`

This endpoint masks recipient email addresses and omits provider request/response bodies.

## WebSocket Messages

Task 6 extends the existing authenticated event socket with user-scoped notification messages:

- `notification.created`
- `notification.updated`

Notification messages are delivered only to the recipient user. Organization-wide event messages remain organization-scoped.

## Email Worker

The worker runs from the backend image as `visionguard-notification-worker`. In Docker Compose it is a separate `notification-worker` service with no public port.

Delivery rows use retry state, attempt counts, processing leases, provider message IDs, and permanent idempotency keys. Transient provider failures retry with exponential backoff and jitter. Permanent failures stop retrying.

## Email Providers

`EMAIL_PROVIDER=console` is the default development provider and does not contact the internet.

`EMAIL_PROVIDER=resend` enables the Resend provider. Required production values:

- `EMAIL_FROM_ADDRESS`
- `RESEND_API_KEY`
- `RESEND_WEBHOOK_SECRET` when webhook processing is enabled

Email content includes only VISION OS branding, safe event type, severity, camera name, optional location text, detected time, and an authenticated dashboard link. Emails do not include snapshots, clips, presigned URLs, RTSP details, camera credentials, Edge credentials, identity metadata, or certainty claims.

## Resend Webhook

`POST /api/v1/webhooks/resend` accepts provider-to-server webhooks without staff-session authentication. The endpoint verifies the Svix-style signature against the raw request body using `RESEND_WEBHOOK_SECRET`.

Valid signed events are processed idempotently by provider event ID. Delivery lookup uses stored provider message ID, not email addresses. Unknown signed event types are acknowledged and ignored.

## Failure Modes

- Redis unavailable: events still commit; cooldown falls back to PostgreSQL history.
- Worker down: evaluations and deliveries remain queued in PostgreSQL.
- Email provider transient failure: delivery retries.
- Email provider permanent failure: delivery is marked failed with a sanitized error code.
- Webhook invalid signature: request is rejected.

## Current Limitations

- WhatsApp support is not implemented in Task 6.
- SMS, mobile push, and native mobile notification channels are not implemented.
- Rule expression language is intentionally not implemented; one rule maps to one event type.
- Real AI and RTSP processing remain outside this task. Anonymous campus metrics are documented separately and do not create notifications.
