# Vision OS V2 Gate 2 Ordered Backlog

> [!IMPORTANT]
> This filename is retained for working-tree compatibility only. The canonical Gate 1
> documents are `VISION_OS_V2_CAPABILITY_AUDIT.md`, `VISION_OS_V2_CONTRACTS.md`,
> `VISION_OS_V2_CLAIMS_REGISTER.md`, and `VISION_OS_V2_GATE_2_BACKLOG.md`.
> If wording conflicts, the canonical files control.

**Gate:** Video Management Core  
**Entry condition:** Gate 1 review and explicit approval  
**Status:** Planned; implementation must not begin automatically

Gate 2 must turn the Gate 1 recording contracts into a reliable Edge-local video
management workflow. It must reuse the existing Edge Agent, camera configuration,
health reporting, authenticated backend and object-storage boundaries.

## Delivery Order

### 2.1 Recording architecture and capacity model

- Define approved segment container/codecs and segment duration.
- Define organization/site/camera recording-policy precedence.
- Define Edge storage-volume discovery, reservation and health contracts.
- Calculate retention from measured bitrates; never promise camera capacity from
  resolution alone.
- Define encryption-at-rest and OS permission requirements for Edge media.

Acceptance evidence:

- Design review covers power loss, disk full, clock changes and corrupt segments.
- Hardware profiles include measured bitrate, disk I/O and retention estimates.
- No local path, RTSP URL or credential enters the cloud catalog.

### 2.2 Edge rolling recorder

- Add one isolated recorder supervisor per camera.
- Write bounded segments atomically and finalize only after integrity checks.
- Persist a local segment catalog with recovery after restart.
- Enforce retention and storage watermarks.
- Expose safe recording, disk and deletion telemetry.

Acceptance evidence:

- Restart and abrupt-termination tests do not corrupt finalized segments.
- One camera failure does not interrupt other recorders.
- Disk pressure deletes only policy-eligible segments and emits an audited degraded
  status.

### 2.3 Segment catalog synchronization

- Implement authenticated Edge segment-catalog ingestion.
- Derive organization and Edge IDs from device authentication.
- Verify camera ownership and idempotency.
- Store safe time/checksum/size/status metadata only.
- Reconcile expired/deleted/missing segments without assuming cloud possession.

Acceptance evidence:

- Cross-tenant camera IDs return not found.
- Duplicate catalog retries create one row.
- Credentials, paths, frames and tensors are schema-rejected.

### 2.4 Playback transport decision and implementation

- Benchmark approved LAN and remote playback options before selection.
- Keep cameras unexposed and use outbound-only Edge connectivity.
- Authorize every playback session by user, organization, camera and time range.
- Support bounded low-bandwidth mode and session expiry.
- Log access without logging signed URLs or tokens.

Acceptance evidence:

- No inbound public RTSP port is required.
- Revoked users and cross-tenant sessions cannot play video.
- Startup, rebuffering and bandwidth are measured on pilot networks.

### 2.5 Timeline and thumbnails

- Query availability from the segment catalog.
- Generate bounded local thumbnails and safe indexes.
- Add playback speed, scrub and missing-footage indicators.
- Display camera timezone while preserving UTC in APIs.
- Do not imply footage exists when the Edge node is unavailable.

Acceptance evidence:

- Timeline gaps match catalog evidence.
- Thumbnails and playback enforce the same authorization.
- No fabricated availability or duration values appear.

### 2.6 Clip extraction and evidence archive

- Implement asynchronous Edge clip extraction across segment boundaries.
- Validate duration, codec, checksum and retention.
- Upload only authorized exported evidence when policy allows.
- Reuse existing object storage and media authorization patterns.
- Make failed/incomplete clips explicit.

Acceptance evidence:

- Clip retries are idempotent.
- Clips reference source camera/time range and preserve audit lineage.
- Raw continuous recording is not uploaded by default.

### 2.7 Revocable external sharing

- Generate high-entropy bearer tokens and store only token digests.
- Require expiry; support revocation, view limits and watermark policy.
- Apply rate limits and audit every create, access and revoke action.
- Prevent share pages from exposing tenant navigation or object keys.

Acceptance evidence:

- Expired, revoked and exhausted links fail closed.
- Tokens and signed object URLs never appear in logs.
- Access does not reveal other clips or organization metadata.

### 2.8 Video walls and camera health

- Add personal and explicitly shared wall layouts.
- Reuse measured camera/Edge health; do not label a camera online from stale data.
- Cap concurrent streams by hardware and network profile.
- Use visible degraded/offline states and reconnect backoff.

Acceptance evidence:

- Wall permissions are camera-scoped.
- Multi-camera playback cannot starve event processing.
- 1/4/8-camera target-hardware measurements include dropped frames and latency.

### 2.9 Retention, legal hold and deletion audit

- Define policy precedence for rolling recordings, clips and archives.
- Add legal-hold contracts only after legal review.
- Make deletion idempotent and auditable.
- Reconcile Edge and cloud evidence state.

Acceptance evidence:

- Eligible media is deleted on schedule.
- Held evidence is never deleted by normal retention.
- Deletion reports contain safe identifiers, not storage secrets.

### 2.10 Gate 2 acceptance

- Fresh install, upgrade and rollback runbooks.
- PostgreSQL migration validation.
- Edge disk/restart/network failure tests.
- Security review of streaming, sharing and storage.
- At least one licensed local test source through record, timeline, playback, clip,
  archive and deletion.
- Multi-camera soak on approved hardware.

Gate 3 search, monitoring-agent APIs and incident workflows begin only after these
checks pass and the user explicitly approves continuation.

## Explicitly Deferred Beyond Gate 2

- natural-language search execution
- cross-camera journey reconstruction
- autonomous investigation
- access control, emergency and visitor modules
- face recognition, biometric identity and licence-plate recognition
- production claims for unvalidated detector packs