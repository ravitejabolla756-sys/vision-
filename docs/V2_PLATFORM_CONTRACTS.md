# Vision OS V2 Platform Contracts

> [!IMPORTANT]
> This filename is retained for working-tree compatibility only. The canonical Gate 1
> documents are `VISION_OS_V2_CAPABILITY_AUDIT.md`, `VISION_OS_V2_CONTRACTS.md`,
> `VISION_OS_V2_CLAIMS_REGISTER.md`, and `VISION_OS_V2_GATE_2_BACKLOG.md`.
> If wording conflicts, the canonical files control.

**Version:** `vision-os-v2-gate1`  
**Lifecycle:** Contract-only; routes are not exposed in Gate 1  
**Canonical API prefix:** `/api/v1`

Gate 1 establishes stable domain terminology, relational contracts and typed request
schemas. It intentionally does not create placeholder endpoints or background jobs.
Gate 2 and Gate 3 must implement these contracts behind authenticated services.

## Global Contract Rules

- `organization_id` is derived from staff or Edge authentication and is never accepted
  from a request body.
- All IDs are UUIDs and all timestamps are UTC ISO 8601 values.
- All lists use cursor pagination unless a bounded nested resource is documented.
- Cross-tenant resources return `404` without revealing existence.
- All writes create an audit record in the same transaction or reliable outbox flow.
- Camera URLs, usernames, passwords, raw frames and raw tensors are prohibited.
- Detector scores use `model_score` or `detector_score`; they are never labelled
  probability or accuracy.
- Contract-only routes return no production behavior until their delivery gate is
  explicitly implemented and accepted.

## Domain Relationships

```mermaid
flowchart TD
  Organization --> Site
  Site --> Building
  Building --> Floor
  Site --> Area
  Floor --> Area
  Site --> Camera
  Camera --> RecordingPolicy
  Camera --> RecordingSegment
  RecordingSegment --> Clip
  Clip --> ClipShareLink
  SearchJob --> SearchResult
  SearchResult --> Clip
  MonitoringAgent --> MonitoringAgentVersion
  MonitoringAgentVersion --> MonitoringAgentAssignment
  Incident --> IncidentEvidence
  IncidentEvidence --> Event
  IncidentEvidence --> Clip
  IncidentEvidence --> SearchResult
  EdgeDevice --> RuntimeTelemetrySample
  Camera --> RuntimeTelemetrySample
```

Every table in this diagram except `Organization` includes `organization_id`.
`RecordingSegment` stores a safe Edge segment identifier, not an Edge filesystem path.
`ClipShareLink` stores only a token digest; the raw bearer token is returned once by a
future share service and is never persisted or logged.

## Reserved Route Contracts

These route shapes are reserved and must not be advertised as available in Gate 1.

### Site hierarchy

```text
GET    /api/v1/sites
POST   /api/v1/sites
GET    /api/v1/sites/{site_id}/buildings
POST   /api/v1/sites/{site_id}/buildings
GET    /api/v1/buildings/{building_id}/floors
POST   /api/v1/buildings/{building_id}/floors
GET    /api/v1/sites/{site_id}/areas
POST   /api/v1/sites/{site_id}/areas
```

The existing model-registry site routes remain unchanged until a backward-compatible
site-service extraction is approved.

### Recording and clips

```text
GET    /api/v1/recording-policies
POST   /api/v1/recording-policies
PATCH  /api/v1/recording-policies/{recording_policy_id}
POST   /api/v1/edge/recording-segments
GET    /api/v1/cameras/{camera_id}/recording-segments
POST   /api/v1/clips
GET    /api/v1/clips/{clip_id}
POST   /api/v1/clips/{clip_id}/share-links
POST   /api/v1/clips/{clip_id}/revoke
POST   /api/v1/share-links/{share_link_id}/revoke
```

A future segment-catalog request contains only camera, time range, byte count,
checksum, status and expiry. It never contains local paths or RTSP details.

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

### Structured search

```text
POST   /api/v1/search-jobs
GET    /api/v1/search-jobs/{search_job_id}
GET    /api/v1/search-jobs/{search_job_id}/results
POST   /api/v1/search-jobs/{search_job_id}/cancel
```

OpenAPI request example:

```json
{
  "query_text": "vehicles entering the north gate this morning",
  "filters": {
    "from_time": "2026-07-29T06:00:00Z",
    "to_time": "2026-07-29T12:00:00Z",
    "site_ids": [],
    "camera_ids": [],
    "zone_ids": [],
    "object_classes": ["car", "bus", "truck"],
    "directions": ["entry"],
    "event_types": [],
    "minimum_count": 1
  }
}
```

The server must show `interpreted_filters` before a natural-language translation is
executed. A result is valid only when it references stored playable evidence. The
current contract limits one search to 31 days and does not support face, identity or
plate fields.

### Monitoring agents

```text
GET    /api/v1/agents
POST   /api/v1/agents
POST   /api/v1/agents/{agent_id}/versions
POST   /api/v1/agent-versions/{agent_version_id}/assignments
POST   /api/v1/agent-versions/{agent_version_id}/evaluate
POST   /api/v1/agent-assignments/{assignment_id}/pause
```

An agent version contains explicit capability, rule configuration, provider
requirements, evidence windows and evaluation state. Plain-language authoring may
propose a configuration, but an authorized user must review the compiled rule before
activation.

Only these initial capabilities may enter implementation before separate model packs:

- person or vehicle presence
- line crossing and direction
- normalized-zone intrusion
- loitering
- occupancy/crowd thresholds
- persistent anonymous counting
- camera offline/obstructed/degraded health

### Incidents and evidence

```text
GET    /api/v1/incidents
POST   /api/v1/incidents
GET    /api/v1/incidents/{incident_id}
PATCH  /api/v1/incidents/{incident_id}
POST   /api/v1/incidents/{incident_id}/acknowledge
POST   /api/v1/incidents/{incident_id}/evidence
POST   /api/v1/incidents/{incident_id}/resolve
POST   /api/v1/incidents/{incident_id}/close
```

OpenAPI request example:

```json
{
  "site_id": "f26a8949-cbb4-4a12-97d0-eb36a5eb9c7c",
  "title": "Restricted-area entry review",
  "description": "Operator review required.",
  "severity": "medium",
  "owner_user_id": null
}
```

Incident severity is selected from policy and human context. It must not be inferred
from detector confidence alone. Evidence references an existing event, clip or search
result; raw media is not embedded in incident JSON.

### Runtime telemetry

```text
POST   /api/v1/edge/runtime-telemetry
GET    /api/v1/edge-devices/{edge_device_id}/runtime-telemetry
GET    /api/v1/cameras/{camera_id}/runtime-telemetry
```

The Edge authentication context supplies organization and Edge device. Accepted
measurements include provider, active device, model/tracker versions, fallback state,
FPS, p95 latency, frame age, dropped frames, queue depth and bounded resource values.
Credentials, RTSP URLs, raw frames and tensors are rejected.

## Schema Locations

- Hierarchy: `backend/app/api/schemas/v2_hierarchy.py`
- Recording/clips: `backend/app/api/schemas/v2_recording.py`
- Search/agents/incidents: `backend/app/api/schemas/v2_investigation.py`
- Runtime telemetry: `backend/app/api/schemas/v2_runtime.py`
- Shared unsafe-field validation: `backend/app/api/schemas/v2_safety.py`

Pydantic `json_schema_extra.examples` provide the OpenAPI examples. When a Gate 2 or
Gate 3 route references one of these schemas, FastAPI will include its example in the
OpenAPI component schema.

## Backward-Compatible Migration

Revision `20260729_01` is additive. It does not rename or delete existing school,
event, camera, site, metric, pilot or model-registry tables. Downgrade removes only
Gate 1 tables in reverse dependency order.

The migration adds:

- `buildings`, `floors`, `areas`
- `recording_policies`, `recording_segments`, `clips`, `clip_share_links`
- `search_jobs`, `search_results`
- `monitoring_agents`, `monitoring_agent_versions`, `monitoring_agent_assignments`
- `incidents`, `incident_evidence`
- `runtime_telemetry_samples`

No continuous video, token, credential, raw frame, raw tensor or model weight is stored
in these tables.