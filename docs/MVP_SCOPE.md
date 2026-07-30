# VisionGuard AI MVP Scope

This document is the canonical scope for the first VisionGuard AI MVP. It resolves conflicts in older planning documents and supersedes any legacy feature list that includes broader detection, billing, native mobile, Kubernetes, or multi-region deployment.

The first-MVP boundary remains unchanged. Approved post-MVP phases are registered
separately below and do not retroactively change the acceptance criteria of earlier
phases.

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

## Approved Post-MVP Scope

### Phase 17: Persistent Multi-Class Detection, Tracking And Counting

Phase 17 extends the Edge Agent after the person-only MVP with anonymous, edge-local
multi-class detection and counting for:

- person
- car
- bus
- van, only when a selected model has a documented native or explicitly configured
  class
- truck
- motorcycle
- bicycle

Phase 17 must preserve the original model class, keep tracker state isolated per
camera, prevent repeat counts for the same active visit, and use bounded
latest-frame scheduling. It may store and synchronize compact count events only in
its later approved gates; it must never upload continuous video or camera
credentials.

Phase 17 is delivered through four gated increments:

1. Edge detection, tracking, and counting foundation.
2. Durable count-event storage and idempotent cloud synchronization.
3. Dashboard and organization-scoped real-time analytics.
4. Annotated evaluation and performance acceptance.

Each gate requires validation before the next begins. Phase 10 remains focused on the intended production person detector for intrusion
and crowd rules and is not replaced or renamed by Phase 17. That purpose is not a
production-acceptance claim; licensed annotated evaluation and deployment evidence
remain required.

Phase 17 does not introduce face recognition, biometric identification,
licence-plate recognition, identity tracking, or cloud video processing.

### Gate 17.5: NVIDIA Production Video-AI Runtime

Gate 17.5 is an optional post-MVP acceleration path. Gate 17.5A adds a
model-vendor-neutral provider boundary, safe local capability diagnostics, a
loopback metadata-only DeepStream contract, and an NvDCF adapter. The existing
ONNX/CPU detector remains available and is the explicit fallback. Vision OS
continues to own unique-visit, line, zone, event, and count rules.

Gate 17.5B production deployment and Gate 17.5C custom training are registered
but not implemented. No NVIDIA accuracy or capacity improvement is claimed
without a licensed trained model, annotated evaluation, and target-hardware
measurements.

### Gate 17.6: Intel OpenVINO Runtime Activation And Evaluation

Gate 17.6 is an approved development-hardware acceleration path for Intel Arc.
It connects the same `/demo`, detector contract, per-camera tracker, canonical
counter, and bounded frame scheduler to native OpenVINO. Strict GPU mode must
fail if OpenVINO does not report GPU execution; normal mode may explicitly fall
back through OpenVINO CPU to the existing ONNX CPU provider. NVIDIA provider
architecture and the custom-model-training gate remain unchanged.

Runtime acceleration is not an accuracy claim. Licensed annotated footage and
per-class detection, ID-switch, counting, and false-positive measurements remain
required before pilot or production acceptance.

### Phase 18: Vision OS Copilot

The permission-aware V2 Copilot described by Phase 18 is planned and not implemented.
The repository separately contains a legacy opt-in Ollama event-summary endpoint and
optional Gemini notification enrichment. Those paths are partial advisory utilities;
they do not implement the Phase 18 tool authorization, source-citation, media-consent,
provider-governance, or evaluation contract and must not be advertised as Phase 18.
Provider keys remain server-side. Any selected event-media disclosure requires an
explicit, tenant-authorized, audited policy; continuous streams and credentials remain
prohibited.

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

## Vision OS V2 Transformation Program

The first MVP and Phases 17-18 retain their existing purpose and acceptance criteria.
A separate Vision OS V2 program is approved to evolve the product into an India-first,
Edge-local physical intelligence platform without claiming immediate feature parity
with any market benchmark.

V2 launches around two solution packs only: Education & Institutional Safety and
Manufacturing & Warehouse Safety. The horizontal foundation is Vision Video, followed
by structured search, validated monitoring agents and incident cases. Access control,
emergency management and visitor management remain later products.

V2 delivery is gated:

1. Product Truth and Platform Contracts.
2. Video Management Core.
3. Search, Agents and Incidents.
4. Production Pilot Acceptance.
5. Later Platform Expansion.

Gate 1 adds only evidence-led documentation, additive database contracts, strict typed
schemas and tests. It does not make continuous recording, timeline playback, search,
agents, incidents, video walls, ONVIF discovery or secure remote streaming available.
See `VISION_OS_V2_CAPABILITY_AUDIT.md`, `VISION_OS_V2_CONTRACTS.md`,
`VISION_OS_V2_CLAIMS_REGISTER.md` and `VISION_OS_V2_GATE_2_BACKLOG.md`.