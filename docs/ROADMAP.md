# VisionGuard AI Canonical Roadmap

This roadmap is the canonical ordered phase index. It works with
`MVP_SCOPE.md`, `ARCHITECTURE_V1.md`, and `IMPLEMENTATION_CHECKLIST.md`. The older
`06_Implementation_Plan_VisionGuard_AI.md` is historical planning material and does
not override these documents.

## Foundation And MVP

| Phase | Purpose |
| --- | --- |
| 0 | Repository and development foundation |
| 1 | Database foundation |
| 2 | Authentication and authorization |
| 3 | Organization and staff management |
| 4 | Edge pairing and heartbeat |
| 5 | Camera registration and health |
| 6 | Zones and alert rules |
| 7 | Simulated events and dashboard workflow |
| 8 | Anonymous campus metrics |
| 9 | Edge Agent foundations |
| 10 | Production person detection for intrusion and crowd rules |
| 11 | Notifications |
| 12 | Basic analytics and audit logs |
| 13 | Retention, hardening, and pilot readiness |

Phase 10 remains person-focused and is not replaced by later detector or counting
work.

## Post-MVP Operations

| Phase | Purpose |
| --- | --- |
| 14 | Model registry and controlled rollout |
| 15 | Production multi-camera Edge hardening |
| 16 | Measurable customer pilot operations |
| 17 | Persistent multi-class detection, tracking, and counting |
| 18 | Permission-aware Vision OS Copilot grounded in authorized product data |

## Phase 17 Delivery Gates

| Gate | Scope | Entry condition |
| --- | --- | --- |
| 17.1 | Edge multi-class detection, per-camera tracking, in-memory unique visits, line and zone counting, bounded latest-frame scheduling | Approved |
| 17.2 | Durable Edge count events, outbox synchronization, cloud migrations and idempotent aggregates | Gate 17.1 validated and explicitly approved |
| 17.3 | Dashboard counters, historical filters, class overlays, and organization-scoped real-time updates | Gate 17.2 validated and explicitly approved |
| 17.4 | Annotated evaluation, ID-switch metrics, multi-camera performance, latency, dropped frames, and isolation acceptance | Gate 17.3 validated and explicitly approved |
| 17.5A | Provider contract, NVIDIA doctor, local DeepStream metadata boundary, NvDCF adapter, explicit ONNX/CPU fallback | Approved architecture expansion |
| 17.5B | Supported DeepStream deployment, TAO/TensorRT loading, tuning, decoding, telemetry, and target-hardware benchmarks | Gate 17.5A reviewed and explicitly approved |
| 17.5C | Licensed custom dataset, TAO training, class evaluation, export, versioning, and rollback | Gate 17.5B reviewed and real dataset approved |
| 17.6 | Native Intel OpenVINO provider, strict Intel Arc activation, local analyzer integration, diagnostics, annotated evaluation, and ONNX/OpenVINO benchmark evidence | Intel Arc and approved checksum-validated ONNX model available |

Phase 17 keeps continuous video, raw frames, RTSP credentials, and inference tensors
on the Edge device. It excludes facial recognition, biometric identification,
licence-plate recognition, and cloud video processing.

## Phase 18 Delivery Gates

Phase 18 is registered but not implemented. It begins only after Gate 17.5A is
reviewed and explicitly continued.

| Gate | Planned scope |
| --- | --- |
| 18.1 | Permission-aware tools over tenant-scoped Vision OS counts, events, health, zones, and analytics |
| 18.2 | Gemini behind a provider abstraction with server-side secrets, limits, health, audit, and organization controls |
| 18.3 | Explicit opt-in analysis of one authorized event snapshot or short clip |
| 18.4 | Grounded Copilot UI with sources, time range, provider, incompleteness warnings, and no autonomous writes |

Numerical truth remains in deterministic Vision OS APIs and database queries.
A generative provider never becomes the authoritative source for counts.

## Vision OS V2 Transformation Gates

The V2 program does not renumber or redefine Phases 0-18.

| Gate | Purpose | Current state |
| --- | --- | --- |
| V2 Gate 1 | Product truth, canonical terminology, additive domain/database/API contracts, tests and Gate 2 backlog | PARTIAL; PostgreSQL migration acceptance, Playwright E2E, and a clean Edge format gate remain |
| V2 Gate 2 | Edge rolling recording, segment catalog, playback, timeline, clips, archive/share, walls and storage health | Planned; explicit approval required |
| V2 Gate 3 | Evidence-backed search, reviewed rule authoring, monitoring agents, incidents and reports | Planned; Gate 2 acceptance required |
| V2 Gate 4 | Target-hardware runtime, soak, recovery, security, evaluation and pilot acceptance | Planned; Gate 3 acceptance required |
| V2 Gate 5 | Cross-camera investigation and later access/emergency/visitor products | Planned; separate market and governance approval required |

The current capability ledger is `VISION_OS_V2_CAPABILITY_AUDIT.md`; contract shapes
are in `VISION_OS_V2_CONTRACTS.md`. No gate is complete from UI screenshots, schemas, mocked
detections or configured provider names alone.