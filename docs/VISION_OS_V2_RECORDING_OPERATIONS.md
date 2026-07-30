# Vision OS V2 Recording Operations

This runbook covers Gate 2A Edge-only rolling recording. It does not enable
historical playback or cloud video storage.

## Before enabling a camera

1. Confirm the camera is assigned to the paired Edge device and a site.
2. Store its RTSP endpoint and credentials with `visionguard-edge
   camera-credentials set`; never place them in cloud configuration.
3. Create an enabled organization/site/camera recording policy.
4. Set a dedicated recording root that is not a drive root or user home.
5. Size the retention window and free-space reserve for measured bitrate.
6. Confirm `ffmpeg` and `ffprobe` are installed and runnable by the service user.
7. Run `visionguard-edge camera-test --camera-id <uuid>`.
8. Start the normal `visionguard-edge serve` service.

## Diagnostics

```powershell
visionguard-edge health
visionguard-edge recording-status
visionguard-edge recording-retention --dry-run
visionguard-edge cameras
```

These commands report safe IDs, counts, sizes, lifecycle states, and failure
codes. They must not print RTSP URLs, credentials, or absolute media paths.

Common safe failure codes:

- `credential_unavailable`: configure or rotate the local credential.
- `stream_unavailable`: verify camera reachability and RTSP transport locally.
- `unsupported_recording_format`: source copying cannot satisfy the approved
  MP4 contract; do not silently enable transcoding.
- `storage_reserve`: recording paused because the configured reserve cannot be
  maintained.
- `clock_discontinuity`: inspect host time synchronization; do not change the
  host clock during diagnosis.
- `catalogue_failure`: protect the SQLite files and check local disk health.

## Recovery behavior

- Camera loss opens a gap and bounded exponential retry continues.
- A successful segment closes open camera gaps as recovered.
- Controlled service stop closes FFmpeg and records `MANUAL_STOP`.
- Startup validates `WRITING`, available, missing, and orphan media.
- Valid recoverable files are finalized; invalid files are quarantined.
- Cloud outage does not stop local recording. Verified metadata remains in the
  catalogue and retries idempotently.
- A failed delete remains `PENDING_DELETE` and is retried safely.

Never manually rename catalogue files or move segment directories between
cameras. Preserve the catalogue SQLite file together with its `-wal`/`-shm`
files during an offline backup.

## MediaMTX laboratory acceptance

```powershell
docker compose -f edge-agent/docker-compose.rtsp-test.yml up -d
ffprobe -v error -rtsp_transport tcp `
  -show_entries stream=codec_name,width,height -of json `
  rtsp://127.0.0.1:8554/synthetic
ffprobe -v error -rtsp_transport tcp `
  -show_entries stream=codec_name,width,height -of json `
  rtsp://127.0.0.1:8554/synthetic-2

cd edge-agent
.\.venv\Scripts\python.exe scripts\gate2a_mediamtx_acceptance.py `
  --output-directory .gate2a-acceptance `
  --segments-per-camera 2 `
  --segment-seconds 3
```

The compose publishers use one-second H.264 keyframes so short source-remux
segments begin cleanly. This setting is laboratory-only and is not an automatic
production-camera change.

For disconnect/reconnect evidence, run
`scripts/gate2a_supervisor_acceptance.py` for a bounded interval, stop
`synthetic-publisher-2`, then start it again before the interval ends. Expected
safe evidence includes `CAMERA_DISCONNECTED` and at least one recovered gap.

## Incident-safe cleanup

Stop only the named synthetic stack:

```powershell
docker compose -f edge-agent/docker-compose.rtsp-test.yml down
```

Delete acceptance output only after resolving its absolute path and confirming
it is inside the Edge Agent workspace. Never recursively delete an unresolved
path, recording root, drive root, or home directory.

## Escalation

Escalate when:

- repeated corrupt segments occur on a real camera;
- free space remains below reserve after eligible retention;
- the catalogue cannot open or reconcile;
- recorder processes do not exit within the configured shutdown timeout;
- the same camera repeatedly opens clock-discontinuity gaps;
- metadata backlog grows after backend recovery.

Capture safe logs, `recording-status`, Docker/container health when applicable,
FFmpeg/ffprobe versions, camera/Edge IDs, and UTC timestamps. Do not attach
credentials, RTSP URLs, raw continuous video, or absolute local paths.
