# VisionGuard AI MVP Scope

This document is the canonical scope for the first VisionGuard AI MVP. It resolves conflicts in older planning documents and supersedes any legacy feature list that includes broader detection, billing, native mobile, Kubernetes, or multi-region deployment.

## Product Goal

Deliver a school-focused safety platform that processes camera feeds inside the school network, uploads only event evidence, and gives authorized staff a real-time web dashboard for reviewing and responding to actionable safety events.

## Target Users

- School owners, principals, and administrators who manage safety operations.
- Security supervisors and staff who monitor events and acknowledge alerts.
- Technical installers who pair Edge Agents and register cameras during setup.

## Included In First MVP

1. School organization and staff accounts.
2. Authentication and role-based access.
3. Edge-device pairing and heartbeat.
4. Camera registration and camera-health monitoring.
5. Person detection.
6. Restricted-zone intrusion detection.
7. Crowd-threshold detection.
8. Event snapshots and short video clips.
9. Real-time event dashboard.
10. Event acknowledgement and false-positive feedback.
11. In-app and email notifications.
12. Optional WhatsApp notifications behind a feature flag.
13. Audit logs.
14. Basic analytics.

## Explicitly Excluded From First MVP

- Fight detection.
- Fall detection.
- Fire and smoke detection.
- Weapon detection.
- Face recognition.
- Native Flutter mobile application.
- Push notifications for native mobile apps.
- SMS delivery unless separately approved.
- Billing, invoices, subscriptions, or payment provider integration.
- Kubernetes.
- Microservices.
- Multi-region infrastructure.
- Continuous cloud video streaming or cloud-hosted live camera views.
- Automatic model retraining based on feedback.

## Contradictions Resolved

- Older PRD, TRD, app-flow, implementation, schema, and UI documents reference fight, fire, smoke, fall, weapon, face recognition, native mobile, billing, push notifications, SMS, Kubernetes, and microservices. Those items are not part of the first MVP.
- Older documents mix event retention values of 30, 60, 90 days, and 1 year. This document defines the first MVP retention policy below.
- Older schema notes use PostGIS or geographic polygons for camera zones. First MVP zones use normalized image coordinates between 0 and 1.
- Older documents describe live cloud streaming and mobile live views. First MVP keeps continuous camera streams inside the school network and uploads only event snapshots and short clips.
- Older architecture references microservices. First MVP starts as a modular monolith.

## Edge Versus Cloud Responsibilities

### Edge Agent Responsibilities

- Connect to RTSP cameras inside the school network.
- Keep RTSP credentials local to the Edge Agent whenever possible.
- Run detector interfaces for person detection.
- Evaluate restricted-zone and crowd-threshold rules that require frame-level context.
- Generate event snapshots and short clips.
- Cache events locally while offline.
- Retry event uploads with idempotency keys when connectivity returns.
- Send heartbeat and camera-health status to the backend.
- Never expose continuous camera streams to the cloud.

### Cloud Backend Responsibilities

- Manage organizations, users, roles, Edge Agent pairing, cameras, zones, alert rules, events, acknowledgements, feedback, notifications, audit logs, and analytics.
- Store event metadata in PostgreSQL.
- Store event media in MinIO locally and S3-compatible object storage in production.
- Use Redis for caching, event deduplication, WebSocket fan-out, and background jobs.
- Enforce authentication, authorization, tenant isolation, retention, audit logging, and notification delivery.

### Frontend Responsibilities

- Provide a responsive Next.js web application.
- Support organization setup, staff management, camera registration, zone configuration, dashboard monitoring, event review, acknowledgement, feedback, notifications, and analytics.
- Use REST APIs for normal operations and WebSockets for real-time event updates.

## Media Retention Rules

- Store only event snapshots and short clips. Continuous streams must not be uploaded to cloud storage.
- Event snapshots: retain for 60 days by default.
- Event video clips: retain for 30 days by default.
- Event metadata and audit logs: retain for 1 year by default for pilot operations unless legal, customer, or compliance requirements require a longer retention policy.
- False-positive events follow the same retention policy unless an administrator manually deletes them earlier under an approved policy.
- Archived events may be retained beyond default windows only when explicitly marked and audited.
- Deletion jobs must be auditable and idempotent.

## First Pilot Success Criteria

- One school organization can onboard at least one Edge Agent and register at least four cameras.
- Edge Agent heartbeats and camera-health status update reliably in the dashboard.
- Person, restricted-zone intrusion, and crowd-threshold events can be generated from real or controlled pilot camera feeds.
- Event evidence includes a snapshot and, when configured, a short clip.
- New events appear on the dashboard through WebSockets within 5 seconds after cloud receipt.
- Authorized staff can acknowledge events and submit false-positive feedback.
- In-app and email notifications are delivered for configured rules.
- WhatsApp can be enabled per environment and organization through a feature flag, with no impact when disabled.
- All tenant-scoped data is isolated by `organization_id`.
- No secrets, passwords, tokens, or RTSP credentials appear in application logs.
- Basic analytics show event counts by type, camera, time range, acknowledgement status, and false-positive rate.

