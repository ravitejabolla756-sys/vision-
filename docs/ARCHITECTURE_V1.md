# VisionGuard AI Architecture V1

This architecture starts as a modular monolith with clear internal boundaries. It avoids microservices until production evidence shows that independent deployment or scaling is necessary.

## System Components

### Frontend

- Next.js with TypeScript.
- Responsive web application, not a native Flutter app for the first MVP.
- REST APIs for command/query workflows.
- WebSockets for real-time event, heartbeat, and notification updates.
- Client state must never be the source of truth for authorization or tenant identity.

### Backend

- FastAPI with Python.
- Modular monolith organized by domain modules:
  - Identity and authentication.
  - Organizations and staff.
  - Edge devices.
  - Cameras and zones.
  - Events and evidence.
  - Notifications.
  - Audit logs.
  - Analytics.
  - Anonymous campus metrics.
- SQLAlchemy for persistence.
- Alembic for every schema change.
- Pydantic models for request and response validation.
- Background jobs for notification delivery, retention cleanup, and retry handling.

### Database

- PostgreSQL.
- UUID primary keys.
- UTC timestamps.
- Tenant isolation through `organization_id`.
- Alembic migrations for all schema changes.
- Indexes on high-volume tenant queries such as events by organization, camera, event type, status, and timestamp.
- Camera zones are stored as normalized image coordinates between 0 and 1, not geographic coordinates.

### Redis

Redis is used for:

- Event deduplication windows.
- Background job queue transport.
- Short-lived cache entries.
- WebSocket fan-out and presence signals.
- Rate limiting and idempotency coordination where appropriate.

Redis must not be the durable source of truth for events, users, permissions, camera configuration, or audit logs.

### Object Storage

- MinIO for local development.
- S3-compatible object storage in production.
- Stores event snapshots and short clips only.
- Object keys must include `organization_id` and `event_id` or equivalent partitioning.
- Media access must use authorization-checked backend routes or short-lived signed URLs.

### Edge Agent

- Separate Python process or package deployed inside the school network.
- Connects to RTSP cameras locally.
- Runs detection through replaceable detector interfaces.
- Evaluates restricted zones and crowd thresholds using normalized frame coordinates.
- Uploads event metadata and media evidence to the backend.
- Maintains local offline cache and retries safely.
- Sends device and camera heartbeat status.

### Phase 17 Multi-Class Counting Extension

Phase 17 extends the same Edge Agent and does not create a second application or
cloud video pipeline.

- The approved local ONNX detector emits vendor-neutral detections while preserving
  the original model class.
- Per-camera tracker instances keep anonymous IDs and visit state isolated between
  cameras.
- Counting maintains separate current occupancy, unique visits, line crossings,
  and zone entries by class.
- The capture and inference pipeline uses the existing bounded latest-frame
  scheduler. Superseded or stale frames are dropped instead of accumulating delay.
- CPU, Intel OpenVINO, and NVIDIA CUDA profiles remain selectable. GPU acceleration
  is optional and provider fallback follows the existing explicit policy.
- RTSP URLs, credentials, raw frames, raw tensors, and continuous video remain on
  the Edge device.

Gate 17.1 keeps count state in memory and publishes only local safe telemetry.
Gate 17.2 may add compact durable count events and cloud aggregates through the
existing authenticated outbox architecture. Gate 17.3 may expose tenant-scoped
queries and WebSocket metadata. Gate 17.4 supplies annotated accuracy and target
hardware performance evidence. No later gate begins automatically.

## Gate 17.5 NVIDIA Runtime Boundary

The Edge Agent selects an `ObjectDetector` through a provider factory. Both the
existing ONNX detector and the optional `NvidiaDeepStreamDetector` normalize
model output into the same detection contract. When DeepStream is configured,
an independently supervised local process owns RTSP decode, TAO/TensorRT
inference, and NvDCF. The Edge Agent exchanges only camera ID, frame ID, capture
time, source dimensions, detections, and anonymous tracks over a validated
loopback endpoint. Frame bytes and RTSP credentials are absent from this
metadata lookup.

DeepStream metadata must match the current camera, frame, dimensions, timestamp,
and model version. Stale or mismatched metadata is rejected. Failures use
bounded per-camera backoff, and active provider/fallback state is exposed in
safe health metadata. Vision OS counting and event rules remain authoritative.
The production DeepStream process and trained model belong to later gates.

## Gate 17.6 Intel OpenVINO Runtime Boundary

The provider factory may select the native `IntelOpenVinoDetector` using `GPU`,
`CPU`, or `AUTO`. Strict mode compiles the checksum-validated model for exactly
the requested device and fails startup if that device is unavailable. Normal
mode may try OpenVINO GPU, then OpenVINO CPU, then the existing ONNX CPU runtime.
The selected execution device and fallback state are part of safe diagnostics.

The `/demo` local analyzer uses this same provider factory. Browser frames stay
loopback-only. RTSP capture and inference are separate threads joined by one
latest-frame slot: a new frame replaces an unprocessed frame, stale frames are
dropped, and frame identifiers bind overlays to inference metadata. One
per-camera confirmed ByteTrack-compatible tracker feeds the authoritative Phase
17 counter for visible occupancy, unique visits, and directional crossings.

Generated OpenVINO IR, annotated videos, CSV track logs, and JSON reports remain
local ignored artifacts. RTSP URLs, credentials, raw frames, and tensors are not
included in diagnostics or cloud payloads.

## Phase 18 Copilot Boundary

Deterministic camera intelligence and generative reasoning are separate. The current
legacy Ollama summary route and optional Gemini notification enrichment are partial
advisory paths, not the permission-aware Phase 18 implementation:

```mermaid
flowchart LR
  RTSP["Edge-only RTSP"] --> CV["Configured local provider; NVIDIA remains unvalidated"]
  CV --> Rules["Vision OS tracking, counting, and event rules"]
  Rules --> Data["Tenant-scoped Vision OS data"]
  Data --> Tools["Permission-aware Copilot tools (planned)"]
  Tools --> LLM["Gemini provider (planned)"]
```

Gemini never directly queries PostgreSQL and never supplies authoritative
counts. Phase 18 controllers and UI must depend on a provider-neutral Copilot
service, enforce existing RBAC, validate allowlisted tool inputs/results, and
distinguish stored facts from model inference.

## Architecture Diagram

```mermaid
flowchart LR
    Camera["RTSP Cameras<br/>School Network"] --> Edge["Python Edge Agent<br/>Detection, zones, clips"]
    Edge -->|Heartbeat, events, media upload| API["FastAPI Modular Monolith<br/>/api/v1"]
    API --> DB["PostgreSQL<br/>Tenant data, events, audit"]
    API --> Redis["Redis<br/>Jobs, cache, dedupe, fan-out"]
    API --> Obj["MinIO local / S3-compatible production<br/>Snapshots and clips"]
    API --> Mail["Email Provider"]
    API -. feature flag .-> WA["WhatsApp Provider"]
    Web["Next.js TypeScript Web App"] -->|REST| API
    API -->|WebSockets| Web
```

## Data Flow: Camera To Alert

1. RTSP camera streams remain inside the school network.
2. Edge Agent reads frames from registered cameras.
3. Edge Agent runs person detection through the detector interface.
4. Edge Agent maps detections to normalized coordinates.
5. Edge Agent evaluates:
   - Person detection event rules.
   - Restricted-zone intrusion rules.
   - Crowd-threshold rules.
6. Edge Agent applies local deduplication and captures event evidence.
7. Edge Agent uploads snapshot and short clip objects.
8. Edge Agent sends event metadata to `/api/v1/events/ingest` with an idempotency key.
9. Backend validates Edge Agent authentication and organization ownership.
10. Backend stores event metadata in PostgreSQL.
11. Backend uses Redis for deduplication, background jobs, and WebSocket fan-out.
12. Notification workers send in-app and email notifications. WhatsApp is sent only when the feature flag and organization settings allow it.
13. Web dashboard receives the event over WebSocket.
14. Staff acknowledge, dismiss, or mark false positive.
15. Backend records feedback and audit logs.

## Offline Event Caching And Retry

The Edge Agent must tolerate school internet outages.

- If the backend is unreachable, the Edge Agent stores pending event metadata and media references in a local durable queue.
- Media files remain on local disk until uploaded successfully or expired by local retention policy.
- Each event upload uses a stable idempotency key generated by the Edge Agent.
- Retry uses exponential backoff with jitter.
- Backend event ingestion must be idempotent. Replayed uploads must not create duplicate events or duplicate notifications.
- The Edge Agent must cap local storage usage and expose degraded status when the queue is near capacity.
- Heartbeat payloads include queue depth, oldest pending event age, local storage usage, detector version, and camera status.
- When connectivity returns, the Edge Agent uploads older events first unless configured to prioritize critical active events.

## Detector Replaceability

AI detection must be behind explicit interfaces. The first MVP can use a simple person detector implementation, but the application code must depend on detector contracts rather than a specific model package.

The detector interface must return:

- Detector name and version.
- Frame timestamp in UTC.
- Detection class.
- Confidence score.
- Normalized bounding box coordinates.
- Optional tracking identifier.

This allows future replacement with different model providers or hardware acceleration without rewriting event ingestion, rule evaluation, or dashboard workflows.

Phase 17 class mapping is explicit and reversible. A model class is never silently
promoted to a more specific class. In particular, a generic `car` detection is not
reported as `van`; a future van-capable model must document and map its native class.

## Phase 17 Counting State

Gate 17.1 maintains bounded per-camera state:

- confirmed anonymous tracks with stable local IDs
- globally unique in-memory visit identifiers
- bounded centroid histories and missing-frame counts
- current occupancy and cumulative unique visits by class
- finite normalized line-crossing state
- normalized polygon zone-entry state

The same confirmed visit is counted once per configured action. Temporary
occlusion within the configured lost timeout retains the same visit. Track IDs may
restart after an Edge process restart; persistence across restarts belongs to Gate
17.2.

## Scalability Notes

- The modular monolith can scale horizontally behind a load balancer.
- Stateless API instances depend on PostgreSQL, Redis, and object storage for shared state.
- WebSocket fan-out should use Redis pub/sub or streams so multiple API instances can serve the same organization.
- High-volume event tables should be indexed and may later be partitioned by time and organization.
- Anonymous metric bucket tables should be queried with bounded time ranges and rolled up daily by organization timezone.
- Edge processing limits cloud bandwidth by uploading only event evidence.

## Vision OS V2 Transformation Boundary

V2 retains the modular monolith and separates three responsibility planes:

- **Target Edge data plane (not a Gate 1 capability claim):** RTSP/ONVIF ingest, bounded recording, decode, inference,
  anonymous tracking, local metadata/thumbnails, clip generation, retention and
  store-and-forward queues.
- **Target cloud control plane (partially implemented):** identity, tenant policy, site hierarchy, device fleet,
  safe catalogs, events, incidents, workflows, notifications, audit and retention.
- **Target AI plane (partially implemented):** model registry, signed artifacts, provider selection, assignments,
  evaluation evidence, runtime telemetry, feedback and controlled rollback.

Continuous camera media remains Edge-local by default. Cloud tables may catalog safe
segment metadata and store explicitly authorized evidence clips, but may not store
RTSP credentials, Edge filesystem paths, raw frames or raw tensors.

Gate 1 defines organization-scoped hierarchy, recording, clip, structured-search,
monitoring-agent, incident/evidence and runtime-telemetry contracts. No V2 route or
runtime behavior is exposed until its service gate is implemented. The evidence-led
current-state boundary is maintained in `VISION_OS_V2_CAPABILITY_AUDIT.md` and
`VISION_OS_V2_CLAIMS_REGISTER.md`.