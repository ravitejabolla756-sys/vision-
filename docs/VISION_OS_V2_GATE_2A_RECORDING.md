# Vision OS V2 Gate 2A — Rolling Recording and Segment Catalogue

Status: implemented and validated with bounded synthetic MediaMTX evidence on
2026-07-29. A real target-camera soak is still required. This document does not
claim timeline, playback, clip export, sharing, or full Gate 2 completion.

## Architecture and data flow

```text
encrypted camera credential store
        |
        v
per-camera FFmpeg source-remux worker
        |
        v
*.mp4.part -> ffprobe + SHA-256 -> atomic *.mp4
        |                              |
        v                              v
SQLite segment/gap catalogue      bounded retention
        |
        v
catalogue-backed retry -> Edge-authenticated metadata API -> PostgreSQL
```

Recording workers are independent of detector, tracker, counting, event outbox,
and Ollama execution. A worker failure affects only its camera. The production
Edge supervisor starts, reconciles, and stops recording workers with the normal
`visionguard-edge serve` lifecycle.

The Edge configuration response carries only organization, site, Edge device,
camera, and recording-policy identifiers/settings. RTSP URLs and credentials
remain in the encrypted local credential store.

## Segment format

Gate 2A uses standard MP4 containing a source-copied video stream. FFmpeg is
invoked with an argument array and `shell=False`; video is mapped explicitly and
`-c copy` prevents silent transcoding. A test-camera keyframe interval must be
short enough for bounded remux segments to begin cleanly.

MP4 was selected because the real Windows FFmpeg 8.1.2 + MediaMTX laboratory path
produced playable, duration-bearing H.264 MP4 segments. Matroska source remuxing
was rejected after ffprobe found malformed EBML in this exact lab path. Gate 2A
does not silently fall back to transcoding or another container.

Each segment is written to a `.part` name. A clean FFmpeg exit is followed by
ffprobe validation, size verification, SHA-256 calculation, and an atomic
rename. Only then does the catalogue move the segment to `AVAILABLE/VERIFIED`.

## Configuration

| Environment variable | Default | Purpose |
| --- | ---: | --- |
| `EDGE_AGENT_RECORDING_ENABLED` | `true` | Enables the subsystem; a matching enabled policy is still required |
| `EDGE_AGENT_RECORDING_ROOT` | Edge state directory `/recordings` | Dedicated media root |
| `EDGE_AGENT_RECORDING_CATALOGUE_PATH` | Edge state directory SQLite file | Durable catalogue |
| `EDGE_AGENT_RECORDING_STORAGE_RESERVE_BYTES` | 5 GiB | Minimum free-space reserve |
| `EDGE_AGENT_RECORDING_MAX_CONCURRENT_CAMERAS` | 4 | Recording worker cap, also bounded by the hardware stream profile |
| `EDGE_AGENT_RECORDING_RETRY_BASE_SECONDS` | 1 | Initial retry delay |
| `EDGE_AGENT_RECORDING_RETRY_MAX_SECONDS` | 60 | Maximum exponential backoff |
| `EDGE_AGENT_RECORDING_RETENTION_BATCH_SIZE` | 100 | Maximum decisions per retention pass |
| `EDGE_AGENT_RECORDING_SYNC_BATCH_SIZE` | 100 | Maximum metadata records per cloud submission |

The PostgreSQL recording policy supplies `enabled`, segment duration, retention
days, and audio preference. Policy precedence is camera, then site, then
organization. Cameras without a site are not recording-eligible in Gate 2A.

## Storage layout and safety

```text
recording-root/
  <camera UUID>/<UTC year>/<month>/<day>/<segment UUID>.mp4
  quarantine/<camera UUID>/<segment UUID>.mp4.quarantine
```

Only safe relative locators are stored locally. The path guard rejects absolute
paths, `..`, root/home recording roots, and symlink traversal. Deletion resolves
and verifies the target inside the configured root. Local directories/files use
restrictive modes where the operating system supports them.

## Local catalogue

The SQLite catalogue uses WAL, `synchronous=FULL`, `BEGIN IMMEDIATE`, schema
versioning, indexed camera/time and synchronization lookups, unique segment IDs,
unique relative locators, and transactional lifecycle changes.

Segment fields include ownership IDs, measured UTC time range and duration,
codec/container/resolution, byte size, checksum, safe relative locator,
lifecycle/validation/sync state, retention expiry, protection flags, safe
failure reason, and lifecycle timestamps.

States:

- `WRITING`
- `FINALIZED`
- `AVAILABLE`
- `CORRUPT`
- `QUARANTINED`
- `PENDING_DELETE`
- `DELETED`
- `FAILED`

Gap records include ownership, UTC range, reason, detection source, recovery
state, and an optional related segment. Supported reasons are
`STREAM_UNAVAILABLE`, `CAMERA_DISCONNECTED`, `EDGE_RESTART`, `RECORDER_CRASH`,
`STORAGE_RESERVE`, `OUT_OF_SPACE`, `CLOCK_DISCONTINUITY`, `CORRUPT_SEGMENT`,
`MANUAL_STOP`, `CONFIGURATION_CHANGE`, and `UNKNOWN`.

Startup reconciliation validates unfinished records, recovers playable `.part`
or final files, marks unrecoverable restarts, validates available checksums,
quarantines corrupt media, finds missing catalogued files, and catalogues
ownership-proven UUID-named orphan MP4 files.

## Cloud metadata API

`POST /api/v1/edge/recording-segments`

The endpoint:

- requires a paired Edge bearer credential;
- derives organization and Edge-device ownership from authentication;
- validates camera assignment and site ownership;
- accepts only `available` + `verified` records;
- requires codec, container, resolution, duration, size, checksum, and expiry;
- is idempotent on organization/camera/Edge segment ID;
- rejects conflicting replays and overlapping camera time ranges;
- stores an opaque Edge locator, never a filesystem path;
- rejects unknown fields such as URLs, credentials, and absolute paths.

No video is uploaded by this endpoint. There are no operational timeline,
playback, download, clip, or sharing routes in Gate 2A.

## Retention

Retention evaluates expiration and storage pressure together, oldest eligible
segments first. `WRITING`, protected, evidence-linked, and legal-hold records
are ineligible. Deletion transitions through `PENDING_DELETE`; a missing file is
idempotently completed as `DELETED`, while an interrupted unlink remains
recoverable for the next pass.

`visionguard-edge recording-retention --dry-run` reports only segment IDs,
sizes, and reasons. It never exposes local paths.

## Safe telemetry

Existing camera health metadata receives a `recording` section containing:
state, last finalized time, current gap duration, finalization latency,
recorder restart count, and safe failure code. Aggregate local diagnostics add
bytes recorded, free/total storage, reserve state, corrupt/quarantined count,
catalogue backlog, and cloud synchronization backlog.

## MediaMTX acceptance evidence

Laboratory source: two generated H.264 streams published by real FFmpeg 7.1
containers to MediaMTX 1.19.2. Recorder/validator: local FFmpeg/ffprobe 8.1.2.
This is synthetic laboratory evidence, not a production camera evaluation.

- Two concurrent RTSP streams: 320x240 at 10 FPS and 640x360 at 12 FPS.
- Initial bounded run: four `AVAILABLE/VERIFIED` MP4 segments.
- Segment sizes: 43,788–436,409 bytes.
- Measured durations: 2,300–3,000 ms.
- Every segment: H.264, MP4, 64-character SHA-256.
- Recorder-process restart: two additional verified segments using the same
  catalogue.
- Publisher disconnect/reconnect: explicit `CAMERA_DISCONNECTED` gap and one
  recovered gap; local recording resumed automatically.
- Backend-unavailable run: four verified segments remained in the local sync
  backlog.
- Final end-to-end metadata run: two new verified segments first failed against
  an unavailable backend, then both synchronized through the real Edge client
  and authenticated API into PostgreSQL. The next retry submitted zero records;
  PostgreSQL contained two rows across two cameras with zero duplicate opaque
  locator groups.
- Disposable-file corruption: startup checksum/ffprobe reconciliation moved the
  record to quarantine and emitted `CORRUPT_SEGMENT`.
- PostgreSQL 16 acceptance: one migration cycle plus Gate 2A columns, duration
  constraint, and opaque-locator uniqueness passed.

Temporary media, runtime-only acceptance values, disposable PostgreSQL
containers, backend process/logs, and the MediaMTX laboratory stack were removed
or stopped after validation. No customer credential was used.

## Known limitations and Gate 2B prerequisites

- Real camera codec/keyframe behavior, audio remuxing, clock behavior, NAS
  filesystems, and power-loss recovery need target-hardware testing.
- The laboratory run is minutes, not a 24-hour soak.
- Standard MP4 is finalized only after clean FFmpeg closure; interrupted `.part`
  files may be quarantined instead of recovered.
- PostgreSQL overlap prevention is serialized by a camera row lock in the
  ingestion service; a database-native exclusion constraint remains a future
  hardening option.
- No playback authorization, transport, timeline service, thumbnails, or UI
  exists.

Gate 2B may start only after this Gate 2A report is accepted. Gate 2B must
implement authorized timeline availability and playback without weakening the
Edge-only credential/media boundary.
