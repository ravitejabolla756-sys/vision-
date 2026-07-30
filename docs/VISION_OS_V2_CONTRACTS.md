# Vision OS V2 Platform Contracts

**Contract version:** `vision-os-v2-gate1`  
**API prefix:** `/api/v1`  
**Lifecycle:** Additive contract foundation only; new V2 operational routes are not exposed

Gate 1 defines backward-compatible domain, database and OpenAPI component contracts.
It does not create placeholder services or pretend that recording, playback, search,
clip export, monitoring agents, incidents, or runtime telemetry are operational.
Existing organization, camera, zone, event, alert, notification, Edge, metric, pilot and
model-registry APIs remain unchanged.

## Contract-Wide Rules

### Ownership and tenant isolation

- Staff requests derive `organization_id` and role from the authenticated session.
- Edge requests derive `organization_id` and `edge_device_id` from the authenticated
  Edge identity.
- Request bodies never accept either ownership identifier.
- Every referenced site, building, floor, area, camera, zone, event, segment, clip,
  search result, agent or incident must belong to the authenticated organization.
- A resource outside the authenticated organization returns `404`, without confirming
  that the resource exists.
- Gate 1 stores `organization_id` on every new tenant-owned table. Future services must
  enforce cross-table organization equality transactionally; a foreign key by itself
  is not sufficient.

### Time, identifiers and pagination

- Resource IDs are UUIDs. Edge-created segment idempotency keys are bounded opaque
  strings and are unique within organization and camera scope.
- API timestamps are timezone-aware ISO 8601 values and are normalized to UTC.
- Time ranges are half-open: `from_time <= instant < to_time` unless a response
  explicitly says otherwise.
- List requests use `V2ListQuery`: `limit` defaults to 50, is bounded to 1-100, and
  accepts an opaque URL-safe `cursor` no longer than 512 characters.
- List responses use the existing `PaginatedEnvelope`: `data`, `pagination.limit`,
  `pagination.next_cursor`, `pagination.has_more`, and `meta.request_id`.
- Clients must treat cursor values as opaque and must not derive authorization from
  cursor content.

### Permissions

Permissions are server-derived and may be narrowed by future site/camera assignments.
The contract returns `V2EffectivePermissions` when a workflow needs to explain the
effective scope.

| Operation | Owner | Admin | Operator | Viewer | Edge device |
| --- | --- | --- | --- | --- | --- |
| Read authorized hierarchy/cameras | Yes | Yes | Yes | Yes | Assigned cameras only |
| Manage hierarchy/recording policy | Yes | Yes | No | No | No |
| View authorized recordings/timeline | Yes | Yes | Yes | Policy-dependent | No staff playback session |
| Request clip export | Yes | Yes | Yes | No | Execute assigned job only |
| Create/revoke share link | Yes | Yes | No | No | No |
| Run structured search | Yes | Yes | Yes | Policy-dependent | No |
| Manage monitoring agents/deployments | Yes | Yes | No | No | Report assigned runtime only |
| Create/update incidents | Yes | Yes | Yes | Read only | Ingest assigned evidence only |
| View detailed runtime telemetry | Yes | Yes | Policy-dependent | No | Submit safe samples only |

The table is a minimum policy contract, not an implemented V2 route set. Future route
code must use the existing RBAC dependencies and must add camera/site assignment checks.

### Audit and failures

- Every future write records actor type, actor ID, organization, action, resource type,
  resource ID, timestamp, request ID, and bounded safe metadata through the existing
  audit service or a reliable transactional outbox.
- Responses expose `created_at` and `updated_at` where the resource is mutable, plus
  actor fields such as `created_by_user_id`, `requested_by_user_id`,
  `assigned_by_user_id`, or `added_by_user_id` where applicable.
- Long-running operations expose lifecycle timestamps and a client-safe `V2Failure`.
- Failure codes are bounded to validation, permission, not-found, conflict,
  cancellation, expiry, Edge offline, source unavailable, insufficient recording,
  export failure, deployment failure, or provider unavailable.
- Client failure messages and details must not contain credentials, RTSP URLs, local
  filesystem paths, object-storage keys, raw frames, raw tensors, secrets, or stack
  traces.

### Privacy and media boundary

- RTSP URLs and credentials remain Edge-only.
- Continuous raw camera streams remain Edge-only by default.
- Cloud segment records contain safe catalog metadata, not local paths or media bytes.
- Model weights are not stored in PostgreSQL.
- Search contracts prohibit faces, identity matching, biometric attributes and licence
  plates.
- Detector scores are named `model_score` or `detector_score`; they are model-specific
  scores, not calibrated probabilities or accuracy values.

## Domain Contracts

### 1. Site hierarchy

```text
Organization -> Site -> Building -> Floor -> Area
                    \-> Area
                    \-> Camera -> Zone
```

`Building`, `Floor` and `Area` include organization/site ownership, enabled state,
creation/update timestamps, optional soft-deletion time, and server-derived creator
metadata. A floor requires a building. An area may be site-wide, building-scoped,
floor-scoped, or nested under another area. A zone remains camera-scoped under the
existing camera API; Gate 1 does not rename it.

Lifecycle: `enabled -> disabled -> soft-deleted`. Deletion is unavailable while a
future ownership service detects incompatible active dependencies.

Reserved route family, not active in Gate 1:

```text
GET/POST  /api/v1/sites
GET/POST  /api/v1/sites/{site_id}/buildings
GET/POST  /api/v1/buildings/{building_id}/floors
GET/POST  /api/v1/sites/{site_id}/areas
```

### 2. Recordings and recording segments

`RecordingPolicy` selects organization, site, or camera scope; mode (`continuous`,
`motion`, `event`); bounded retention days; bounded segment duration; audio policy;
and enabled state. Scope precedence is camera, then site, then organization. Actual
recording is not implemented in Gate 1.

`RecordingSegment` is an immutable catalog record with organization, authenticated
Edge device, camera, opaque Edge segment ID, UTC range, byte count, optional SHA-256,
storage tier, lifecycle state, expiry, and audit timestamps. It never contains a path,
RTSP URL, credential, raw frame, or media blob.

Segment lifecycle:

```text
uploading -> available -> expired -> deleted
                  \-> missing
uploading ---------> missing
```

Catalog retries use `(organization_id, camera_id, edge_segment_id)` for idempotency.
A future service must verify that the authenticated Edge device owns the camera.

OpenAPI request example:

```json
{
  "edge_segment_id": "segment-20260729T120000Z-0001",
  "camera_id": "4248ff0d-ac59-4630-a425-e7244b1db29f",
  "started_at": "2026-07-29T12:00:00Z",
  "ended_at": "2026-07-29T12:00:10Z",
  "byte_size": 2048000,
  "checksum_sha256": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
  "status": "available",
  "expires_at": "2026-08-28T12:00:10Z"
}
```

### 3. Timeline availability

Timeline availability is a derived read contract over authorized recording segments;
it is not a claim that playback exists. A request supplies camera, bounded UTC range,
limit and cursor. Each result interval identifies camera, start, end, availability
state, contributing segment count, and safe failure information when unavailable.

Overall availability states are `none`, `partial`, `complete`, and `unknown`.
Gap reasons are `not_recorded`, `edge_offline`, `missing_segment`, `expired`, and
`catalog_unavailable`. Gaps are explicit; the server must never fabricate footage or duration.
Future playback authorization uses the same organization/site/camera permissions as
timeline queries.

Reserved route, not active in Gate 1:

```text
GET /api/v1/cameras/{camera_id}/timeline-availability
```

### 4. Clips and clip export jobs

`Clip` identifies organization, camera, optional event, requester, UTC range, status,
media metadata, retention expiry, revocation and audit timestamps. The contract does
not store continuous recordings in PostgreSQL.

Clip lifecycle:

```text
pending -> ready -> expired
   |         \-> revoked
   \-> failed
```

`ClipExportJob` is the asynchronous command contract. It includes organization, site,
Edge device, camera, requester, idempotency key, source range, lifecycle timestamps,
optional output clip, and bounded failure code. Export jobs never expose Edge paths or storage secrets.

Export lifecycle:

```text
queued -> running -> completed
  |         |------> failed
  |-------> cancelled
completed -> expired
```

Reserved route family, not active in Gate 1:

```text
POST /api/v1/clips
GET  /api/v1/clips/{clip_id}
POST /api/v1/clips/{clip_id}/export-jobs
GET  /api/v1/clip-export-jobs/{job_id}
```

A future evidence archive may reference a ready clip. Revocable sharing requires a
future separately reviewed service that stores only a token digest, requires future
expiry, rate limits access, and audits create/access/revoke actions.

### 5. Search jobs and results

A `SearchJob` includes organization, requester, optional safe query text, validated
structured filters, separately displayed interpreted filters, state, counts, lifecycle
timestamps, expiry and safe failure. A request covers at most 31 days and uses bounded
site/camera/zone/class/direction/event filters.

Search lifecycle:

```text
queued -> running -> completed
  |         \------> failed
  \----------------> cancelled
```

A `SearchResult` belongs to the same organization and search job, identifies an
authorized camera and exactly one stored evidence reference: event, clip, or recording
segment. It also includes occurrence time, rank, optional model score, bounded safe
match metadata and audit timestamps. A result without playable/stored evidence is
invalid.

Reserved route family, not active in Gate 1:

```text
POST /api/v1/search-jobs
GET  /api/v1/search-jobs/{search_job_id}
GET  /api/v1/search-jobs/{search_job_id}/results
POST /api/v1/search-jobs/{search_job_id}/cancel
```

Gate 1 does not implement search execution or natural-language translation.

### 6. Monitoring agents and deployments

A `MonitoringAgent` is organization-owned and contains creator, name, safe reviewed
intent, lifecycle state and audit timestamps. An immutable version adds explicit
capability, bounded safe rule configuration, provider requirements, evidence windows,
evaluation state and publish/validation timestamps.

Agent lifecycle: `draft -> evaluated -> active -> paused -> deprecated`.  
Evaluation lifecycle: `not_evaluated -> passed | failed -> expired`.

An assignment defines the reviewed desired scope at exactly one site or camera, with an
optional camera zone, safe schedule and enabled state. A
`MonitoringAgentDeployment` records the concrete Edge rollout separately from desired
assignment state, including Edge device, camera, configuration SHA-256, deployment state, lifecycle
timestamps and bounded safe failure.

Deployment lifecycle:

```text
queued -> deploying -> active -> paused
   |          \------> failed
active ----------------> revoked
```

Reserved route family, not active in Gate 1:

```text
GET/POST /api/v1/monitoring-agents
POST     /api/v1/monitoring-agents/{agent_id}/versions
POST     /api/v1/monitoring-agent-versions/{version_id}/assignments
GET      /api/v1/monitoring-agent-assignments/{assignment_id}/deployments
```

Only currently supported anonymous person/vehicle presence, line/zone/crowd/counting
and camera-health rules may progress toward implementation without a separately
approved, licensed and evaluated detection pack.

### 7. Incidents, cases and evidence

`Incident` is the Gate 1 case contract. It includes organization, optional site,
creator, optional owner, title, description, policy/human-selected severity, state,
lifecycle timestamps, soft deletion and audit timestamps.

Incident lifecycle:

```text
open -> acknowledged -> investigating -> resolved -> closed
```

Detector confidence alone must never set severity. `IncidentEvidence` belongs to the
same organization and incident, records the adding user and timestamps, and references
exactly one existing event, clip, search result, or existing event-media record. The
`evidence_type` must match that reference; snapshot/file types use `event_media_id`.
Raw media and storage locations are not embedded in incident JSON. Future evidence
removal must be audited rather than silently mutating history.

Reserved route family, not active in Gate 1:

```text
GET/POST /api/v1/incidents
GET/PATCH /api/v1/incidents/{incident_id}
POST /api/v1/incidents/{incident_id}/acknowledge
POST /api/v1/incidents/{incident_id}/evidence
POST /api/v1/incidents/{incident_id}/resolve
POST /api/v1/incidents/{incident_id}/close
```

### 8. Runtime and provider telemetry

`RuntimeTelemetrySample` is an immutable, bounded sample owned by organization and
authenticated Edge device, optionally scoped to a camera. Safe fields include sample
time, provider/device labels, model/tracker versions, fallback flag, FPS, p95 latency,
frame age, dropped frames, queue depth and bounded CPU/RAM/GPU resource values.

Provider state is reported as `available`, `degraded`, or `unavailable`; a configured
provider name is not proof that inference ran. Error codes are bounded and client-safe.
Credentials, RTSP URLs, frames, tensors, local paths and stack traces are rejected.

Reserved route family, not active in Gate 1:

```text
POST /api/v1/edge/runtime-telemetry
GET  /api/v1/edge-devices/{edge_device_id}/runtime-telemetry
GET  /api/v1/cameras/{camera_id}/runtime-telemetry
```

## Database Foundation

The additive Gate 1 migration chain starts with revision `20260729_01`, following the
Phase 17 camera-counting migration. Revision `20260729_02` completes audit/failure
fields and adds `clip_export_jobs` and `monitoring_agent_deployments`. Together they add
tenant-owned hierarchy, recording/clip, search, agent/deployment, incident/evidence and
runtime-telemetry contracts without renaming or deleting existing tables.

Downgrades remove only the new Gate 1 objects in reverse dependency order. They do not
reset the database or destroy pre-existing Vision OS resources. PostgreSQL execution
must be validated before Gate 1 can be accepted for deployment.

## Schema and OpenAPI Locations

- Shared V2 pagination, permissions and failures:
  `backend/app/api/schemas/v2_common.py`
- Unsafe-field/text validation: `backend/app/api/schemas/v2_safety.py`
- Hierarchy: `backend/app/api/schemas/v2_hierarchy.py`
- Recording, timeline, clips and export jobs:
  `backend/app/api/schemas/v2_recording.py`
- Search, monitoring agents/deployments and incidents:
  `backend/app/api/schemas/v2_investigation.py`
- Runtime/provider telemetry: `backend/app/api/schemas/v2_runtime.py`

Pydantic `json_schema_extra.examples` provide safe OpenAPI component examples. Gate 1
must validate the component schemas directly. They do not appear as live paths until a
later gate implements authenticated services and routes.

## Gate 1 Non-Capabilities

These contracts do not implement a rolling recorder, playback transport, thumbnail
worker, clip exporter, archive, share service, search executor, natural-language
compiler, monitoring-agent deployer, incident workflow, telemetry ingestion service,
access control, emergency response, visitor management, or any new AI model.
