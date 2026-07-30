# VisionGuard AI Implementation Checklist

Development must proceed phase by phase. Do not automatically continue to the next phase after completing a task. Each phase must include tests, verification, and documentation updates before it is considered complete.

## Phase 0: Repository And Development Foundation

Scope:

- Establish backend, frontend, Edge Agent, infrastructure, and docs structure.
- Add Docker Compose for local PostgreSQL, Redis, MinIO, backend, frontend, and Edge Agent development.
- Add formatting, linting, type checking, test, and build commands.
- Add environment variable documentation.

Acceptance criteria:

- Local services start from documented commands.
- No secrets are committed.
- Formatting, linting, type checking, tests, and builds have repeatable commands.
- CI can run the same checks intended for local development.

## Phase 1: Database Foundation

Scope:

- Configure PostgreSQL, SQLAlchemy, and Alembic.
- Create initial migrations for organizations, users, roles or memberships, Edge devices, cameras, zones, events, event media, notifications, audit logs, and analytics-friendly indexes.
- Use UUID primary keys.
- Use UTC timestamps.
- Add `organization_id` to every tenant-scoped table.
- Store camera zones as normalized image coordinates between 0 and 1.

Acceptance criteria:

- A fresh database can be migrated from zero.
- Migrations can be downgraded in development.
- Tenant-scoped indexes exist for common queries.
- Schema tests verify required constraints and `organization_id` fields.
- No application source bypasses migrations for schema changes.

## Phase 2: Authentication And Authorization

Scope:

- Implement secure staff authentication.
- Implement role-based access for organization administrators, operators, viewers, and technical installers.
- Bind authenticated users to organization membership.
- Add protected API dependencies for current user and current organization.
- Add audit logs for authentication and security-sensitive actions.

Acceptance criteria:

- Login, logout, token refresh or session renewal, and password handling are implemented securely.
- Role permissions are enforced server-side.
- Cross-organization access attempts fail.
- Authentication tests cover success, failure, expiry, and unauthorized tenant access.
- Passwords, tokens, and secrets never appear in logs.

## Phase 3: Organization And Staff Management

Scope:

- Create organization profile APIs.
- Create staff invitation and account management APIs.
- Build responsive frontend screens for organization and staff management.
- Add audit logs for staff creation, role changes, deactivation, and invitation events.

Acceptance criteria:

- Administrators can invite and manage staff in their organization.
- Non-admin roles cannot change roles or invite privileged users.
- Staff lists are filtered by `organization_id`.
- Tests cover permissions and tenant isolation.

## Phase 4: Edge Device Pairing And Heartbeat

Scope:

- Implement Edge Agent registration and pairing flow.
- Issue scoped Edge Agent credentials.
- Implement heartbeat ingestion.
- Track Edge Agent status, version, queue depth, and last-seen timestamp.
- Build frontend status surfaces.

Acceptance criteria:

- Edge devices can be paired to exactly one organization.
- Heartbeats update status without exposing secrets.
- Missing heartbeats mark devices degraded or offline after documented thresholds.
- Tests cover invalid credentials, revoked devices, replay attempts, and tenant isolation.

## Phase 5: Camera Registration And Health Monitoring

Scope:

- Register cameras through backend APIs and frontend screens.
- Associate cameras with Edge Agents.
- Store only safe camera metadata in the cloud.
- Keep RTSP credentials local to the Edge Agent whenever possible.
- Track camera heartbeat and health.

Acceptance criteria:

- Authorized users can add, update, disable, and view cameras for their organization.
- Camera-health status appears in the dashboard.
- RTSP credentials are never logged or returned by APIs.
- Cross-organization camera access fails.

## Phase 6: Zones And Alert Rules

Scope:

- Implement camera zone configuration with normalized coordinates.
- Implement restricted-zone intrusion rules.
- Implement crowd-threshold rules.
- Configure notification recipients and cooldowns.

Acceptance criteria:

- Zone coordinates validate between 0 and 1.
- Rules can be scoped to organization, camera, and zone.
- Rule changes are audited.
- Tests cover rule validation, permissions, and tenant isolation.

## Phase 7: Simulated Events And Dashboard Workflow

Scope:

- Implement event ingestion using simulated events before real AI integration.
- Implement event list, event detail, acknowledgement, and false-positive feedback.
- Implement WebSocket real-time updates.
- Implement in-app notification records.

Acceptance criteria:

- Simulated person, intrusion, and crowd events flow through the backend and dashboard.
- WebSocket updates are tenant-scoped.
- Acknowledgements and feedback are persisted and audited.
- Idempotency prevents duplicate events and duplicate notification records.

## Phase 8: Anonymous Campus Metrics

Scope:

- Ingest simulated anonymous occupancy, entry, and exit buckets from Edge devices.
- Store metrics separately from Events and Health.
- Add staff aggregate APIs, daily rollups, retention, realtime metric updates, and Edge offline retry.

Acceptance criteria:

- Edge metric retries are idempotent and tenant-isolated.
- Staff APIs return bounded current, summary, timeseries, and breakdown aggregates.
- Daily rollups use organization timezone and are safely recomputable.
- Metric simulation creates no Events, Notifications, media, RTSP, or AI output.

## Phase 9: Edge Agent Foundations

Scope:

- Create the Python Edge Agent runtime.
- Implement configuration loading, device authentication, heartbeat, local queue, upload retry, camera adapters, and detector interfaces.
- Add local media capture for snapshots and short clips.

Acceptance criteria:

- Edge Agent can connect to a test RTSP source or controlled local stream.
- Offline queue persists across restarts.
- Retry behavior is idempotent.
- Heartbeat includes queue and camera status.
- Unit and integration tests cover queue, retry, and authentication behavior.

## Phase 10: Real AI Integration

Scope:

- Implement the first production person detector behind the detector interface.
- Wire person detections into intrusion and crowd rule evaluation.
- Capture event snapshots and clips from actual frame context.

Acceptance criteria:

- Real detector output matches the documented detector contract.
- Person, intrusion, and crowd events are generated from controlled test footage.
- Detector errors degrade gracefully without crashing the Edge Agent.
- No fight, fall, fire, smoke, weapon, or face-recognition logic is introduced in the MVP.

## Phase 11: Notifications

Scope:

- Implement email delivery.
- Implement in-app notification delivery and read state.
- Implement optional WhatsApp delivery behind a feature flag.
- Add notification delivery logs and retries.

Acceptance criteria:

- Email notifications send for configured rules.
- WhatsApp code path is disabled unless the feature flag is enabled.
- Failed notification attempts retry safely and expose status.
- Notification content avoids sensitive unnecessary personal data.

## Phase 12: Basic Analytics And Audit Logs

Scope:

- Build analytics summaries for event counts by type, camera, time range, acknowledgement status, and false-positive rate.
- Complete audit log coverage for security-sensitive and operational actions.
- Add frontend analytics views.

Acceptance criteria:

- Analytics queries are tenant-isolated and indexed.
- Audit logs are immutable through normal application APIs.
- Tests cover analytics filters and audit creation.

## Phase 13: Retention, Hardening, And Pilot Readiness

Scope:

- Implement media and metadata retention jobs.
- Add rate limiting and input hardening.
- Run end-to-end pilot scenarios.
- Complete deployment and operations documentation.

Acceptance criteria:

- Retention jobs delete eligible snapshots and clips according to `/docs/MVP_SCOPE.md`.
- Security checks confirm secrets are not logged.
- End-to-end event flow works from Edge Agent to dashboard to acknowledgement.
- Pilot success criteria in `/docs/MVP_SCOPE.md` are met or documented as gaps.

## Phase 14: Post-MVP Model Registry And Controlled Rollouts

Scope:

- Register tenant-scoped safe model metadata without storing weights in PostgreSQL.
- Enforce evaluated, shadow, canary, approved, deprecated, and revoked release controls.
- Assign models by organization, site, Edge device, camera, and detection pack.
- Keep shadow inference outside the live alert path and restrict canaries to explicit cameras.
- Record anonymous operator feedback, aggregate performance evidence, and immutable audit history.

Acceptance criteria:

- Cross-tenant model, assignment, event feedback, and report access returns not found.
- Edge configuration resolves camera, Edge, site, and organization precedence deterministically.
- Shadow assignments cannot create live alerts, and canary assignments cannot target broad scopes.
- Rollback restores a prior model with complete actor and assignment lineage.
- Performance views display only recorded measurements and explicitly label missing values.
- This phase does not enable excluded detectors or automatic model retraining.


## Phase 15: Production Multi-Camera Edge Hardening

Scope:

- Define CPU, Intel OpenVINO, NVIDIA CUDA, and future TensorRT/DeepStream hardware profiles.
- Isolate RTSP capture per camera and add bounded latest-frame inference scheduling.
- Add provider warm-up/fallback policy, per-model concurrency, and failure isolation.
- Bound outbox, event media, frame memory, log volume, and delivery batches.
- Preserve local inference and checkpointed event delivery through cloud outages.
- Add an explicit real-camera 1/4/8-camera soak-test command and deployment gates.

Acceptance criteria:

- A stalled or failed RTSP stream does not block other camera capture workers.
- Stale frames and superseded pending frames are dropped and measured.
- GPU acceleration remains optional and CPU fallback follows explicit policy.
- Shutdown leaves no FFmpeg or capture-worker leaks.
- Offline events resume without duplicate event ingestion.
- Production model loading requires checksum validation.
- 1/4/8-camera and practical 24-hour reports are recorded on target hardware before production approval.
- Detector thresholds and temporal rules are not changed solely to improve benchmark numbers.

## Phase 16: Measurable Customer Pilot Operations

Scope:

- Configure one explicit pilot workspace per organization with one site, one Edge Agent, two to five cameras, operators, dates, policies, packs, hardware, and known limitations.
- Derive privacy-safe usage, response, review, availability, and pack metrics from recorded tenant evidence.
- Provide a measured dashboard and deterministic JSON/CSV report.
- Guide organization, site, Edge, camera, local-credential, stream, zone, rule, pack, and first-event onboarding.
- Isolate checksum-approved local Demo video workflows from all live customer and founder metrics.
- Provide a disabled-by-default, email-allowlisted founder aggregate.

Acceptance criteria:

- Pilot, camera, operator, heartbeat, missed-event, and Demo rows are tenant-scoped.
- Date-range validation and live/demo/test separation are deterministic and tested.
- Missing uptime, processing, latency, and count evidence remains `null`; no metric is invented.
- Demo media stays bounded, continuous video remains local, and reset cannot change live events.
- Founder metrics are not linked from customer navigation and unauthorized callers receive not found.
- A real pilot still requires target-hardware validation, approved footage, notification verification, operator training, and documented escalation contacts.

## Phase 17: Persistent Multi-Class Detection, Tracking And Counting

Phase 17 is post-MVP work. It does not replace Phase 10, whose purpose and
acceptance criteria remain production person detection for intrusion and crowd
rules.

### Gate 17.1: Edge Detection, Tracking And Counting Foundation

Scope:

- Extend the detector contract for person, car, bus, van, truck, motorcycle, and
  bicycle while preserving the original model class.
- Use the existing approved local ONNX detector and ByteTrack-compatible tracker.
- Isolate tracker and counter state per camera.
- Add confirmation hits, bounded centroid history, class smoothing, and a
  configurable lost timeout.
- Maintain current occupancy and unique visits by class.
- Support frame-entry, finite line-crossing, and normalized polygon zone-entry
  counting.
- Reuse bounded latest-frame scheduling, stale-frame dropping, and CPU/OpenVINO/CUDA
  hardware profiles.
- Add tenant-safe per-camera counting and detection configuration.

Acceptance criteria:

- One confirmed object across repeated frames increments the unique total once.
- Temporary occlusion within the lost timeout does not create a second visit.
- Different cameras never share tracker IDs, visits, or counters.
- Person and each vehicle category remain separate.
- A `car` is never reported as `van` unless the selected model exposes an approved
  van class mapping.
- Only the latest bounded camera frame is scheduled; stale or superseded frames are
  measured and dropped.
- Existing Phase 10 person, intrusion, and crowd behavior remains green.
- Counts are explicitly in-memory until Gate 17.2 and are not represented as
  restart-persistent.

### Gate 17.2: Durable Storage And Cloud Synchronization

Scope:

- Add edge-local durable count-event storage and the existing outbox retry path.
- Add idempotent cloud ingestion, tenant-scoped count-event tables, aggregates,
  offline recovery, and duplicate retry protection.

This gate begins only after Gate 17.1 validation and explicit approval.

### Gate 17.3: Dashboard And Real-Time Analytics

Scope:

- Add live occupancy, persisted daily totals, entry/exit totals, per-class,
  per-camera, and per-zone views.
- Add organization-scoped `count.updated` WebSocket metadata and bounded historical
  filters.

This gate begins only after Gate 17.2 validation and explicit approval.

### Gate 17.4: Evaluation And Performance Acceptance

Scope:

- Add annotated video evaluation, ID-switch and per-class metrics, annotated output,
  JSON reports, multi-camera benchmarks, dropped-frame and capture-to-overlay
  latency evidence, and offline/multi-tenant acceptance.

This gate begins only after Gate 17.3 validation and explicit approval. No
production-readiness claim is permitted without annotated real-world evaluation and
target-hardware measurements.

### Gate 17.5A: NVIDIA Runtime Foundation

- [x] Preserve the existing ONNX/CPU detector and provider fallback.
- [x] Add a model-agnostic detector-provider status contract.
- [x] Add `visionguard-edge doctor --nvidia` capability and remediation output.
- [x] Restrict DeepStream metadata IPC to loopback and exclude frames/credentials.
- [x] Normalize DeepStream detections and preserve original model classes.
- [x] Expose supported, unsupported, and unmapped classes honestly.
- [x] Adapt per-camera NvDCF metadata into existing Vision OS track state.
- [x] Feed provider tracks into existing people, vehicle, multiclass, and rule paths.
- [x] Reject stale/mismatched metadata and bound failure backoff per camera.
- [x] Add deterministic CI tests and a separately marked physical-GPU check.
- [ ] Validate an official DeepStream deployment on approved NVIDIA hardware.
- [ ] Load and evaluate a licensed custom TAO RT-DETR model.

The unchecked items belong to Gates 17.5B and 17.5C. They are not Gate 17.5A
completion criteria and must not be represented as implemented.

### Gate 17.5B: NVIDIA Production Runtime (Planned)

Official container/process deployment, engine loading, hardware decode, NvDCF
tuning, FP16/optional calibrated INT8, batching only after benchmarking, GPU
telemetry, RTSP soak tests, capacity, and latency evidence. Requires explicit
approval after Gate 17.5A review.

### Gate 17.5C: Custom Model Training (Planned)

Licensed dataset policy, Indian vehicle annotations, camera-separated
train/validation/test splits, TAO conversion/training, per-class and small-object
evaluation, export, model registry, and rollback. Test-camera footage must not
appear in both training and final evaluation.

### Gate 17.6: Intel OpenVINO Runtime Activation And Evaluation

- [x] Detect installed OpenVINO devices and report the selected device safely.
- [x] Add a native `IntelOpenVinoDetector` behind the shared provider contract.
- [x] Enforce strict GPU mode without silent CPU or mock fallback.
- [x] Preserve normal OpenVINO GPU to OpenVINO CPU to ONNX CPU fallback.
- [x] Connect the local analyzer to the provider factory and actual runtime status.
- [x] Use one bounded latest-frame RTSP slot and expose scheduling telemetry.
- [x] Use confirmed per-camera tracking and the canonical Phase 17 counter.
- [x] Expose provider, device, model, tracker, FPS, latency, frame age, queues,
  dropped frames, tracks, occupancy, visits, entries, exits, and errors locally.
- [x] Add a local annotated-video counting evaluator with JSON and CSV output.
- [ ] Complete licensed ground-truth accuracy and ID-switch evaluation.
- [x] Record the prior local ONNX CPU, OpenVINO CPU, and OpenVINO GPU runtime matrix.
- [ ] Repeat the runtime matrix with the current approved model and deployment configuration.

Gate 17.6 does not rename Gate 17.5C, remove NVIDIA support, or establish model
accuracy. OpenVINO acceleration is accepted only when the runtime reports an
Intel GPU execution device.

## Phase 18: Vision OS Copilot (Planned)

- [ ] Define permission-aware analytics tool contracts.
- [ ] Add a Copilot provider abstraction and verify the then-current Gemini SDK/model.
- [ ] Add server-side secret, timeout, retry, rate, cost, audit, and tenant controls.
- [ ] Add disabled-by-default selected-event-media consent and audit.
- [ ] Add grounded UI with source/time/provider/incompleteness disclosure.

No Phase 18 production code or Gemini integration is part of Gate 17.5A.

## Vision OS V2 Transformation Program

This program is independent of the existing numbered phase purposes above. No gate
begins automatically.

### V2 Gate 1: Product Truth And Platform Contracts

- [x] Reconcile repository capabilities as IMPLEMENTED, PARTIAL, SIMULATED, ABSENT or
  BLOCKED.
- [x] Freeze unsupported provider, accuracy, production, live-video and investigation
  claims in canonical documents and affected UI wording.
- [x] Define organization/site/building/floor/area contracts.
- [x] Define safe recording policy, segment catalog, clip and share-link contracts.
- [x] Define structured search, versioned monitoring-agent, incident/evidence and safe
  runtime-telemetry contracts.
- [x] Add an additive Alembic migration with downgrade support.
- [x] Add strict typed request schemas, OpenAPI examples and unsafe-field rejection.
- [x] Add migration-cycle, tenant-scope and schema regression tests.
- [ ] Validate the migration against a production-like PostgreSQL environment.
- [x] Complete full backend, frontend unit/regression, and Edge regression test suites.
- [ ] Install or approve the Playwright Chromium runtime and execute authenticated frontend E2E.
- [ ] Resolve the two pre-existing Edge Ruff format-check findings before a clean release gate.
- [ ] Obtain explicit approval before V2 Gate 2.

### V2 Gate 2: Video Management Core

Planned only: rolling Edge recording, segment retention/catalog synchronization,
authorized playback, timeline/thumbnails, clip extraction, archive/share, video walls,
health and storage acceptance. Ordered work is in `VISION_OS_V2_GATE_2_BACKLOG.md`.

### V2 Gate 3: Search, Agents And Incidents

Planned only: evidence-backed structured search, reviewed natural-language filter
translation, validated agent lifecycle, incident acknowledgement/assignment/evidence,
reports and audit.

### V2 Gate 4: Production Pilot Acceptance

Planned only: target-runtime validation, security/failure/upgrade tests, annotated
per-agent evaluation, installation runbooks and acceptance on approved cameras and
hardware.

### V2 Gate 5: Platform Expansion

Planned only: deeper investigation, access-event integrations, emergency management,
visitor management and branded Edge hardware after demand and governance validation.