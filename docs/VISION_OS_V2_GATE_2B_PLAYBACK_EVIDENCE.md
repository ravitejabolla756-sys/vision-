# Vision OS V2 Gate 2B — Timeline, Playback, Thumbnails and Evidence Archive

Status: implementation foundation added. Full Gate 2B acceptance is **not** closed until real Edge packaging, object-storage upload, signed playback, browser playback, thumbnail retrieval, clip archive and failure recovery are validated end to end.

## Scope implemented

Gate 2B extends the Gate 2A recording metadata foundation with:

- cloud-side timeline availability derived from synchronized recording segment metadata;
- explicit gap reporting using cloud gap records and missing coverage between segments;
- short-lived playback job contracts that do not expose RTSP URLs, Edge local paths or raw camera credentials;
- Edge-polled media job APIs for preparing and uploading authorized playback media;
- thumbnail job metadata and signed thumbnail URL contracts;
- an evidence archive contract for preserving completed clips;
- an authenticated recordings workspace at `/recordings`;
- an Edge packaging utility that validates source segment checksums before generating bounded MP4 playback media or JPEG thumbnails.

The implementation keeps continuous video Edge-local. Only specifically requested, authorized derived media is eligible for object-storage upload.

## Backend architecture

New additive tables:

- `recording_gaps`
- `recording_playback_jobs`
- `recording_thumbnails`
- `evidence_archives`

The backend derives tenant ownership from authenticated staff sessions or paired Edge devices. Staff routes never trust `organization_id` from request bodies. Cross-tenant and unassigned-camera access must fail closed.

The timeline service returns:

- real availability intervals from `recording_segments`;
- explicit gap records when present;
- inferred unavailable intervals where requested coverage has no available segment.

Playback jobs are accepted only when the requested camera/time range is covered by available synchronized segments. The service records source segment IDs and exposes a signed URL only after the Edge device marks the job ready.

## Edge architecture

`EdgePlaybackPackager` is intentionally separate from detector, tracker, counting, recording and event-outbox logic. It:

- resolves source media through the existing recording path guard;
- rejects missing, symlinked, path-traversal or checksum-mismatched source segments;
- verifies media with `ffprobe`;
- creates playback media with FFmpeg concat source-copy;
- creates thumbnails using bounded FFmpeg frame extraction;
- cleans up per-job working directories.

The current Gate 2B closure wires a bounded long-running Edge media-job worker into `visionguard-edge serve`. The worker starts with the normal Edge runtime, stops during service shutdown, polls authenticated recording media jobs, claims playback/thumbnail jobs, validates local source segments through `EdgePlaybackPackager`, uploads derived media through short-lived backend-issued upload URLs and removes per-job working files after completion or failure.

## Frontend architecture

The `/recordings` page is authenticated and uses real API calls. It displays:

- camera selection from the existing dashboard data;
- requested time range;
- real timeline intervals and gaps;
- playback job status;
- signed playback URL only when the job is ready;
- thumbnail jobs and signed thumbnail images when available;
- security wording that camera credentials and continuous footage remain Edge-local.

No fake footage, fake timeline coverage or demo-only media is used.

## Security boundaries

- RTSP URLs and camera credentials remain local to the Edge Agent.
- Cloud APIs store opaque Edge segment locators, not local filesystem paths.
- Signed URLs are generated only for derived media after authorization.
- Mutating staff routes use CSRF-protected authenticated sessions.
- Viewer roles can request read-only timeline/playback views but cannot create evidence archives.
- Evidence archives store lineage and metadata, not identities or biometric data.

## Validation performed

Focused validation currently covers:

- playback/gap contract behavior;
- idempotent playback-job creation;
- Edge media-job poll, state and completion APIs;
- evidence archive authorization;
- existing Gate 2A segment ingestion behavior;
- Edge MP4 packaging, thumbnail generation, cleanup and checksum/path rejection;
- frontend type, lint and formatting checks.

## Known limitations

- No real object-storage upload-to-browser playback E2E has been accepted.
- No signed URL revocation drill has been run.
- No browser playback acceptance has been run against a real uploaded clip.
- No multi-camera playback concurrency benchmark has been run.
- No network outage, upload retry, partial-upload cleanup or object-store failure drill has been completed for Gate 2B media jobs.
- Clip export remains metadata/contract-level except for completed `Clip` archive preservation.
- Fine-grained multi-site camera permissions remain a Gate 2 priority after the current coarse owner/admin/operator/viewer roles.

## Gate verdict

Gate 2B is **not fully accepted** on this evidence. The implementation is ready for focused integration hardening and real media-path acceptance, not production playback.
## Prompt 33 closure update — 2026-07-30

Implemented during this closure:

- `visionguard-edge serve` now starts and stops a bounded `RecordingMediaWorker` when recording and media-worker settings are enabled.
- Edge media polling uses paired Edge authentication and backend-controlled media job IDs, storage keys and upload URLs.
- The worker processes playback MP4 jobs and thumbnail JPEG jobs through the existing `EdgePlaybackPackager`; local media resolution still goes through traversal, symlink and checksum guards.
- `RecordingSegment.cloud_payload()` now syncs the relative Edge media locator instead of the segment ID, so playback jobs can resolve local source segments without exposing absolute paths.
- The backend Edge media-job endpoint now returns thumbnail jobs as well as playback jobs and accepts thumbnail claim/complete state updates.
- Focused tests cover Edge worker lifecycle processing, relative locator sync, backend thumbnail job polling/completion and private signed URL readiness.

Still not accepted in this closure:

- The full MediaMTX-to-authenticated-browser path was not run.
- Clip export across segment boundaries is not implemented/validated as a real runtime workflow.
- Evidence preservation does not yet perform independent object-copy SHA-256 verification or immutable lineage enforcement.
- Outage, duplicate-delivery, expired-URL, permission-revocation and retention-protection drills were not completed against real services.
- No production-camera, soak or capacity evidence exists.

