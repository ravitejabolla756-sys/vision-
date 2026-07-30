# Vision OS V2 Video Playback Operations

This runbook describes the current Gate 2B playback foundation. It is not a production operations certificate.

## Operating model

1. Gate 2A records camera video into bounded Edge-local MP4 segments.
2. The Edge Agent syncs safe segment metadata to the backend.
3. A staff user opens `/recordings` and requests a camera/time range.
4. The backend verifies tenant/camera ownership and checks segment coverage.
5. If the range is covered, the backend creates a playback job.
6. The Edge device polls for jobs, prepares bounded derived media from local segments and uploads only that authorized result.
7. The backend returns a short-lived signed playback URL only after the job is ready.

Continuous video is not uploaded. Camera credentials and RTSP URLs are not sent to the cloud or browser.

## Required environment

- Gate 2A recording enabled and synchronizing segment metadata.
- Object storage configured for private media artifacts.
- Edge device paired with the organization and assigned cameras.
- FFmpeg and FFprobe installed on the Edge host.
- Network egress from Edge to backend/object storage.

## Safe verification checklist

Use only approved local or customer-authorized footage.

1. Start one camera recording and confirm segment metadata reaches the backend.
2. Open `/recordings` as an authorized staff user.
3. Request a time range fully covered by available segments.
4. Confirm the backend creates one playback job for repeated requests with the same idempotency key.
5. Confirm the Edge device polls the job, verifies segment checksums and prepares media.
6. Confirm the browser receives a signed URL only after the job is ready.
7. Confirm the video plays without exposing RTSP credentials, Edge filesystem paths or object keys in logs.
8. Confirm missing coverage returns a safe unavailable response instead of fabricated footage.
9. Confirm a viewer cannot create evidence archives.
10. Confirm cleanup removes expired job work directories and temporary files.

## Failure handling

- Missing source segment: mark the job failed with a safe failure code.
- Checksum mismatch: reject the source media and mark the job failed.
- Unsupported exact cut: fail safely; do not fabricate trimmed media.
- Edge offline: leave the job pending until timeout/expiry.
- Object-storage upload failure: retry within bounded policy, then fail safely.
- Revoked access: future requests fail closed; signed URL expiry bounds existing access.

## Metrics to collect before acceptance

- playback job queue time;
- Edge packaging latency;
- upload latency and retries;
- browser startup delay;
- rebuffer count;
- failed playback jobs by reason;
- object-storage bytes and retention;
- concurrent playback sessions;
- Edge CPU/RAM/disk impact while recording and detecting continue;
- signed URL expiry/revocation behavior.

## Prohibited operational shortcuts

- Do not expose camera RTSP streams directly to the browser.
- Do not store RTSP credentials, local media paths, raw frames or tensors in cloud telemetry.
- Do not create fake intervals, fake clips, fake thumbnails or fake evidence.
- Do not weaken detector, tracker or event logic to improve playback performance.
- Do not claim production playback until real end-to-end acceptance passes.
## Integrated worker lifecycle

`visionguard-edge serve` now owns the recording media worker lifecycle when recording is enabled and `EDGE_AGENT_RECORDING_MEDIA_WORKER_ENABLED=true`.

Worker flow:

1. Poll `/api/v1/edge/recording-media-jobs` with the paired Edge credential.
2. Claim the job and move it through preparation/upload states.
3. Resolve only backend-authorized source segment locators under the local recording root.
4. Recompute source checksums before packaging.
5. Package MP4 playback or JPEG thumbnail media using FFmpeg/ffprobe argument arrays.
6. Upload the derived media to the backend-issued private object-storage URL.
7. Complete the job with content type, byte size and SHA-256.
8. Delete the per-job working directory.

Configuration:

- `EDGE_AGENT_RECORDING_MEDIA_WORKER_ENABLED`
- `EDGE_AGENT_RECORDING_MEDIA_WORK_ROOT`
- `EDGE_AGENT_RECORDING_MEDIA_JOB_POLL_INTERVAL_SECONDS`
- `EDGE_AGENT_RECORDING_MEDIA_JOB_BATCH_SIZE`

Acceptance boundary: the worker is integrated and covered by focused tests, but full Gate 2B runtime acceptance still requires MediaMTX, backend, MinIO and authenticated Chromium evidence.

