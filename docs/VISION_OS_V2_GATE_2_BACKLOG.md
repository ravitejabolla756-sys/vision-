# Vision OS V2 Gate 2 Backlog

**Gate:** Video Management Core  
**Status:** Gate 2A accepted with bounded synthetic evidence; Gate 2B implementation foundation added but not fully accepted; Gate 2 is not complete  
**Entry condition:** Gate 1 accepted on 29 July 2026; explicit user approval is still
required before Gate 2 starts

Gate 2 must reuse the current Edge Agent, camera configuration, authenticated backend,
event outbox, media authorization, audit and dashboard architecture. Camera credentials,
RTSP URLs and continuous raw video stay Edge-only. No task below authorizes facial
recognition, biometric identity, licence-plate recognition, cloud video analysis, new
AI models, access control, emergency response, visitor management or search execution.

Gate 1 entry evidence includes a PostgreSQL 16.14 migration round-trip through
`20260729_02`, authenticated Chromium acceptance, complete backend/frontend/Edge
regressions and clean repository diff checks. Gate 2A adds an Edge recorder,
catalogue, retention and safe metadata-sync foundation with bounded synthetic
MediaMTX evidence. It is not customer-camera, playback, or full Gate 2 acceptance.

The delivery order below is mandatory.

## Priority 1 - Rolling Local Recording

Gate 2A implementation status: **PARTIAL**. The isolated per-camera recorder,
source-copy MP4 finalization, recovery paths and bounded two-stream synthetic
MediaMTX checks exist. Target-camera bitrate/capacity measurement, power-loss
testing and a multi-camera soak remain open acceptance work.

Build an isolated Edge-local recorder supervisor per assigned camera.

Scope:

- select and document approved codec/container and bounded segment duration;
- write segments atomically and finalize only after integrity validation;
- keep RTSP credentials and local paths out of logs and cloud payloads;
- recover after camera reconnect, Edge restart, power loss and corrupt partial files;
- isolate one recorder failure from every other camera and from event inference;
- expose safe local recorder state without exposing media locations.

Acceptance:

- real FFmpeg/approved recorder execution on licensed local sources;
- abrupt-stop/restart tests leave finalized segments readable and partial segments safe;
- one-camera failure does not stop another camera;
- CPU, RAM, disk I/O and dropped-frame measurements on approved hardware;
- no inbound public RTSP port and no continuous cloud upload.

Dependencies: approved storage layout, encryption-at-rest policy, measured camera
bitrates and capacity guardrails.

## Priority 2 - Recording Segment Catalog

Gate 2A implementation status: **PARTIAL**. The durable Edge SQLite catalogue,
gap records, authenticated tenant-derived metadata API, idempotency rules and
PostgreSQL schema exist. Realistic-volume index measurement and prolonged offline
recovery remain open acceptance work.

Persist and synchronize safe segment metadata using the Gate 1 contract.

Scope:

- Edge-local durable catalog keyed by camera and opaque Edge segment ID;
- authenticated, tenant-derived cloud ingestion;
- organization/site/camera/Edge ownership validation;
- idempotent retry and reconciliation for available, missing, expired and deleted
  states;
- store time range, byte count, checksum, storage tier and state only.

Acceptance:

- duplicate retries create one catalog record;
- cross-tenant and unassigned-camera references return `404`;
- credentials, URLs, paths, frames, tensors and media blobs are schema-rejected;
- offline catalog backlog drains safely after reconnect without duplicate rows;
- PostgreSQL indexes are measured against realistic segment volume.

Dependencies: Priority 1 finalized-segment contract and Edge authentication.

## Priority 3 - Retention

Gate 2A implementation status: **PARTIAL**. Deterministic expiry/storage-pressure
selection, protected-media exclusions, restart-safe pending deletion and dry-run
diagnostics exist. Deployment-specific legal-hold, encryption-at-rest, capacity and
deletion-audit acceptance remain open.

Enforce bounded local media usage through explicit organization/site/camera policies.

Scope:

- precedence: camera, site, organization;
- storage reservations, high/critical watermarks and fail-safe behavior;
- scheduled expiry and idempotent deletion;
- safe degraded/offline telemetry and deletion audit;
- explicit policy for event snapshots, exported clips and future legal hold;
- no fixed retention/compliance promise in product wording.

Acceptance:

- disk-pressure tests delete only eligible segments in deterministic order;
- retained/archived evidence is not silently deleted;
- restart during deletion reconciles safely;
- deletion records contain safe IDs, actor/reason/time, never storage secrets;
- measured bitrate/capacity report replaces resolution-based guesses.

Dependencies: Priorities 1-2 and legal/security review of retention policy.

## Priority 4 - Timeline and Playback

Gate 2B implementation status: **PARTIAL**. Cloud timeline availability, explicit gap reporting, playback-job contracts, Edge media-job polling endpoints, signed derived-media URL responses and an authenticated `/recordings` workspace exist. The real Edge worker loop, object-storage upload-to-browser playback, revocation drill, network outage recovery and multi-camera playback benchmark remain open acceptance work.

Implement authorized availability queries and an accepted Edge-to-client playback
transport.

Scope:

- derive timeline intervals and explicit gaps from the segment catalog;
- benchmark LAN and remote playback options before selecting a transport;
- use outbound-only Edge connectivity; never expose camera RTSP publicly;
- authorize every session by organization, user role, site/camera assignment and time;
- support expiry/revocation and safe audit without logging tokens or signed URLs;
- show UTC-backed data in the configured camera/site timezone;
- show unavailable/Edge-offline state rather than fabricated footage.

Acceptance:

- cross-tenant, revoked-user and unauthorized-camera playback fails closed;
- timeline gaps match catalog evidence exactly;
- startup delay, rebuffering, bandwidth, CPU/RAM and concurrent-session limits are
  measured on pilot networks;
- playback failure cannot stop Edge detection/event delivery;
- no browser receives raw camera credentials.

Dependencies: Priorities 1-3, transport threat model and camera permission contract.

## Priority 5 - Thumbnails

Gate 2B implementation status: **PARTIAL**. Thumbnail job metadata, authorization contracts, signed URL responses and an Edge FFmpeg thumbnail utility exist. A full generation worker, object-storage upload path, expiry cleanup and browser acceptance on real uploaded thumbnails remain open acceptance work.

Generate bounded Edge-local thumbnails and safe timeline indexes.

Scope:

- generate at policy-bounded intervals or event boundaries;
- use separate quotas and cleanup from continuous segments;
- authorize thumbnails with the same tenant/site/camera/time permissions as playback;
- avoid faces/identity enrichment and never upload continuous frames;
- communicate missing thumbnail versus missing footage distinctly.

Acceptance:

- thumbnail timestamps map to real available segments;
- cross-tenant access is impossible;
- generation queues are bounded and cannot starve inference/recording;
- storage expiry and restart recovery are deterministic;
- generated media and local indexes remain ignored by Git.

Dependencies: Priorities 2-4 and approved image retention policy.

## Priority 6 - Clip Export and Evidence Archive

Gate 2B implementation status: **PARTIAL**. Evidence archive metadata can preserve completed clip lineage with tenant/role checks. Full clip extraction across segment boundaries, archive-media copy/immutability, sharing, revocation, deletion drills and failure recovery remain open acceptance work.

Implement the Gate 1 asynchronous export-job lifecycle and authorized evidence archive.

Scope:

- extract bounded clips across segment boundaries on the Edge device;
- validate requested time range, source availability, duration, codec and checksum;
- make queued/running/completed/failed/cancelled/expired states explicit;
- use idempotency keys, bounded retries and rollback-safe cleanup;
- upload only a specifically authorized export when policy allows;
- preserve camera/time/event/requester lineage and audit records;
- add revocable sharing only through a separately reviewed digest-only token service.

Acceptance:

- repeated export requests with the same idempotency key create one job/result;
- missing segments return a safe failure and never fabricate a clip;
- cross-tenant references and unauthorized ranges fail closed;
- object keys, credentials, signed URLs and raw tokens never appear in logs;
- expired/revoked evidence is inaccessible and deletion is auditable.

Dependencies: Priorities 1-5, object-storage security review and archive policy.

## Priority 7 - Live Video Walls

Add authorized multi-camera views only after playback behavior is accepted.

Scope:

- personal layouts and explicitly shared organization layouts;
- per-camera permissions and visible degraded/offline state;
- hardware/network concurrency caps and adaptive low-bandwidth mode;
- reconnect backoff and stream failure isolation;
- protect inference, recording, outbox and event latency from wall demand.

Acceptance:

- wall membership never grants camera access;
- one failed camera does not interrupt other tiles;
- 1/4/8-camera measurements include capture-to-display delay, rebuffering, dropped
  frames, CPU/GPU/RAM and bandwidth;
- wall load does not breach accepted event/inference latency budgets;
- no UI labels an event WebSocket as a live video stream.

Dependencies: Priority 4 playback, Priority 5 thumbnails and resource scheduler policy.

## Priority 8 - Multi-Site Camera Permissions

Complete fine-grained authorization for hierarchy, playback, export, walls and evidence.

Scope:

- explicit user/group assignments at organization, site and camera scope;
- server-derived effective permissions with deny-by-default behavior;
- consistent enforcement across REST, WebSocket, playback, thumbnail, export, share and
  audit queries;
- safe revocation propagation to active sessions and future jobs;
- migration path that preserves existing owner/admin behavior.

Acceptance:

- exhaustive tenant, site and camera isolation tests for owner/admin/operator/viewer;
- assignment escalation and ID-enumeration attacks fail closed;
- revoked access terminates or expires active playback/export/share capability;
- WebSocket messages and analytics remain organization/camera scoped;
- all permission changes are audited with actor, target, previous and new scope.

Dependencies: accepted permission design and every preceding Gate 2 surface.

## Cross-Cutting Gate 2 Acceptance

Gate 2 is not complete until all priorities pass:

- fresh PostgreSQL install plus upgrade/downgrade coverage for every migration added by
  Gate 2 (the Gate 1 chain through `20260729_02` is already accepted);
- real Edge recorder/media runtime, not mocked hardware or simulated NVIDIA execution;
- camera restart, Edge restart, network outage, disk-full and corrupt-segment tests;
- tenant isolation, CSRF/authentication, authorization, rate-limit and audit review;
- outbox/idempotency acceptance during prolonged cloud outage and recovery;
- bounded disk/RAM/CPU/GPU/log/media usage;
- at least one properly licensed local source through record, catalog, retention,
  timeline, playback, thumbnail, clip export, archive and deletion;
- multi-camera soak on approved target hardware with documented limitations;
- no secrets, RTSP URLs, local paths, continuous frames or tensors in cloud telemetry.

## Explicitly Deferred Beyond Gate 2

- structured or natural-language search execution;
- cross-camera journey reconstruction;
- autonomous investigation;
- new monitoring-agent model packs;
- access control, emergency response and visitor management;
- facial recognition, biometric identification and licence-plate recognition;
- any production, accuracy, compliance, capacity or reliability claim without accepted
  evidence.

Gate 3 begins only after Gate 2 is explicitly accepted. No backlog item begins
automatically.


