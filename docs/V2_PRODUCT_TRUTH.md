# Vision OS V2 Product Truth Ledger

> [!IMPORTANT]
> This filename is retained for working-tree compatibility only. The canonical Gate 1
> documents are `VISION_OS_V2_CAPABILITY_AUDIT.md`, `VISION_OS_V2_CONTRACTS.md`,
> `VISION_OS_V2_CLAIMS_REGISTER.md`, and `VISION_OS_V2_GATE_2_BACKLOG.md`.
> If wording conflicts, the canonical files control.

**Version:** 1.0  
**Date:** 29 July 2026  
**Status:** Canonical Gate 1 evidence ledger

This document reconciles the Coram-class transformation blueprint with the live
repository. It does not establish production readiness, model accuracy, camera
capacity, customer adoption, or commercial performance.

## Capability States

- **Implemented:** a real product path exists and has automated coverage. This label
  does not imply field validation or production readiness.
- **Partial:** some real components exist, but the end-to-end workflow or acceptance
  evidence is incomplete.
- **Demo or simulated:** explicitly isolated test/demo behavior exists and must never
  be presented as live customer evidence.
- **Contract-only:** Gate 1 data and API contracts exist, but no service or route is
  exposed yet.
- **Absent:** no supported implementation was found.

## Implemented Foundations

| Capability | State | Repository evidence | Truth boundary |
| --- | --- | --- | --- |
| Organizations, users, invitations and roles | Implemented | `backend/app/db/models/organization.py`, `user.py`, `staff_invitation.py`; auth/staff routes and tests | Tenant and role enforcement still requires deployment security validation. |
| Audit records | Implemented | `backend/app/db/models/audit_log.py`, `backend/app/services/audit.py` | Coverage must be expanded when V2 write services are implemented. |
| Edge pairing and heartbeat | Implemented | `backend/app/api/routes/edge_devices.py`, `edge.py`; Edge identity/client/runtime modules | This is device management, not a managed NVR appliance. |
| Camera registration, zones and health | Implemented | camera/zone/health models, routes, services and tests | Cloud APIs store safe metadata; Edge-local credentials are not returned. |
| Event ingestion and lifecycle | Implemented | event/media/action models, event service/routes and tests | Event records are not continuous recording or a VMS timeline. |
| Offline event outbox | Implemented | `edge-agent/src/visionguard_edge/event_outbox.py`, delivery tests | Real long-duration outage acceptance remains a deployment gate. |
| WebSocket event updates | Implemented | realtime routes/service/client and tests | “Connected” means the event channel, not a live video stream. |
| Alert rules and notification records | Implemented | alert and notification routes/services/workers/tests | Provider delivery must be validated per pilot environment. |
| Model registry and controlled rollout contracts | Implemented | model-registry migration, models, services, routes and tests | Model weights remain outside PostgreSQL; recorded values only. |
| Local detector/provider boundary | Implemented | ONNX, OpenVINO and provider-factory modules | A configured provider is not proof of target-hardware capacity or accuracy. |
| Anonymous per-camera tracking/counting foundation | Implemented | Phase 17 detector, tracker, counter, scheduler and tests | Counts are not accepted as accurate until annotated evaluation passes. |
| Local `/demo` analyzer | Implemented | local analyzer Edge modules, `/demo` UI and focused tests | Local browser/loopback workflow only; not cloud VMS playback. |

## Partial Capabilities

| Capability | State | What exists | Missing acceptance evidence or workflow |
| --- | --- | --- | --- |
| Multi-site hierarchy | Partial | `sites` table and optional camera `site_id`; Gate 1 adds building/floor/area models and migration | No tenant-scoped hierarchy services, routes, UI or migration of school-specific naming. |
| Event media | Partial | Snapshot/short-clip upload and authorized signed access | No rolling recording, segment retention worker, timeline, archive or revocable share service. |
| Live camera experience | Partial | Edge-local analyzer preview and camera counting workspace | No supported remote streaming protocol, video wall, PTZ, bandwidth adaptation or synchronized playback. |
| Analytics | Partial | Event lists, anonymous metric APIs and pilot reporting | Historical aggregates and VMS timeline analytics are incomplete; the UI must not synthesize values. |
| Person and vehicle intelligence | Partial | Local model inference, tracking, rule modules and counters | No licensed annotated field evaluation, false-alert rate or target-camera acceptance. |
| Copilot | Partial | Existing advisory summary service and UI hooks | No permission-aware V2 tool layer, evidence retrieval, source citations or accepted provider governance. |
| Pilot operations | Partial | Pilot workspace, metrics/report contracts and demo separation | No real customer acceptance, target-hardware soak or measured production reliability. |
| NVIDIA path | Partial | Provider boundary, diagnostics, metadata contract and adapter | No supported NVIDIA host/runtime/engine/model benchmark. Do not claim DeepStream execution. |

## Demo Or Simulated Capability

| Capability | State | Boundary |
| --- | --- | --- |
| Simulated event workflow | Demo or simulated | It validates event/dashboard plumbing only and is never model evidence. |
| Approved local demo sessions | Demo or simulated | Must stay labelled Demo and excluded from pilot, founder and live metrics. |
| Deterministic detector fixtures | Demo or simulated | Unit-test evidence only; not measured inference on licensed annotated footage. |

## Gate 1 Contract-Only Capability

The `20260729_01` migration and new typed schemas establish additive contracts for:

- building, floor and area hierarchy
- recording policy and safe segment catalog metadata
- clip lifecycle and token-digest share records
- structured search jobs and evidence-backed results
- versioned monitoring agents and assignments
- incidents and evidence references
- safe runtime/provider telemetry

These tables and schemas are **contract-only**. Gate 1 exposes no new operational
route and creates no recording, clip, search result, incident or alert automatically.

## Absent Capabilities

The following must remain labelled planned or absent:

- ONVIF discovery and bulk camera import
- continuous rolling recording runtime
- storage-volume management and forecasting
- timeline playback, thumbnail indexing, scrubbing and synchronized playback
- personal/shared video walls
- PTZ control
- secure remote video streaming or outbound video tunnel
- operational clip extraction, archive and revocable sharing services
- structured search execution and local metadata index
- natural-language-to-filter compilation
- cross-camera journey reconstruction or re-identification
- deep/autonomous investigation
- full incident assignment, collaboration, SLA and report workflow
- native access control, emergency management and visitor management
- native mobile applications
- reliable PPE, helmet, fight, fall, fire, smoke or weapon production agents
- face recognition, biometric identity and licence-plate recognition

## Frozen Claims

Until the corresponding gate produces evidence, Vision OS must not claim:

- production readiness or pilot readiness
- Coram feature parity
- guaranteed safety, prevention or response
- a generic accuracy percentage
- NVIDIA, TensorRT, DeepStream or NvDCF execution without active runtime evidence
- continuous recording, video walls, timeline search or remote live video
- natural-language video understanding or cross-camera identity tracking
- customer, revenue, usage or field-performance results that were not recorded

Detector confidence is a model-specific score. It is not the probability that the
reported event is true and must not determine incident severity by itself.

## Gate 1 Evidence Added

- SQLAlchemy models and backward-compatible Alembic migration `20260729_01`
- strict request/response contracts with bounded OpenAPI examples
- tenant-scope, migration-cycle and unsafe-field regression tests
- UI wording that distinguishes the event WebSocket from live video
- analytics derived only from loaded event timestamps; no fabricated timeline values

## Remaining Gate 1 Limitations

- Contract tables do not yet enforce cross-table organization equality with composite
  foreign keys; every future service must verify ownership in the authenticated tenant.
- Site is currently defined in the model-registry module and should move to a dedicated
  platform module only through a separately reviewed refactor.
- No V2 write API is exposed in Gate 1, so audit actions and RBAC policy matrices are
  design requirements for Gate 2/3, not operational claims.
- PostgreSQL migration execution still requires deployment-environment validation in
  addition to the SQLite migration-cycle tests.