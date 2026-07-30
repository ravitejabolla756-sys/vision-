# Production Multi-Camera Edge Deployment

> **Acceptance status (29 July 2026):** This is a target deployment runbook, not
> production-acceptance evidence. The current host has no configured detector model,
> is not paired to a backend, and has no NVIDIA runtime. Real multi-camera soak,
> Docker/MediaMTX, target-camera accuracy, capacity, and recovery acceptance remain
> blocked.

## Purpose and safety boundary

This runtime hardens camera transport, inference scheduling, local storage, and cloud delivery. It does not change detector confidence thresholds, persistence rules, or evaluation labels. Continuous RTSP video, RTSP URLs, camera credentials, raw tensors, and full tracking histories stay on the Edge Agent.

The target runtime command is:

```powershell
visionguard-edge serve
```

Use `streams` only as a one-pass diagnostic. GPU acceleration is optional.

## Runtime architecture

Each selected camera has one isolated capture worker and one FFmpeg child process. A slow, reconnecting, or failed camera cannot block capture from another camera. Capture workers submit to a shared latest-frame scheduler with these controls:

- one pending frame per camera; a newer frame replaces an older pending frame;
- stale frames are rejected before inference;
- pending-camera and total-frame-byte caps enforce backpressure;
- camera priority can be based on configured pack policy; references to fire/smoke or fall priorities do not validate or enable those packs;
- a camera is never inferred concurrently with itself;
- shared model workers use a bounded per-model semaphore;
- batch inference remains disabled until a target-hardware benchmark demonstrates a benefit without harmful event delay;
- processor failure is counted and isolated from other cameras;
- shutdown stops capture, terminates FFmpeg, drops pending frames, joins workers, and reports leaks.

The runtime uses cached safe camera configuration when the cloud is unavailable. Local inference and event creation continue. Event metadata and evidence enter a bounded SQLite outbox and media directory. Delivery checkpoints cloud event creation and each media type independently; retries reuse the stable `edge_event_id` and resume after the last completed stage.

## Hardware profiles

Profile limits are conservative starting envelopes, not capacity claims. Validate them with the opt-in soak test on the exact CPU, RAM, storage, camera codecs, resolutions, models, and provider packages used by the customer.

| Profile | Provider order | Default stream ceiling | Capture / inference FPS | Workers / per-model concurrency | Status |
|---|---|---:|---:|---:|---|
| `cpu-development` | CPU | 4 | 2 / 1 | 1 / 1 | Selectable development policy; capacity unvalidated |
| `intel-openvino` | OpenVINO, CPU | 8 | 3 / 2 | 2 / 2 | Selectable policy; current native runtime has no configured model |
| `nvidia-cuda` | CUDA, CPU | 16 | 4 / 3 | 3 / 2 | Policy only on this host; NVIDIA runtime acceptance blocked |
| `nvidia-tensorrt-future` | TensorRT, CUDA, CPU | 16 | 4 / 3 | 3 / 2 | Policy only; runtime refuses production use |

`EDGE_AGENT_RTSP_MAX_CONCURRENT_STREAMS` can lower a profile ceiling. It cannot raise the ceiling defined by the selected profile. Provider fallback is explicit and reported by the ONNX runtime. CUDA deployments must assign a per-model GPU arena limit based on the total VRAM budget and number of simultaneously loaded models. Set `EDGE_AGENT_ALLOW_PROVIDER_FALLBACK=false` where silent CPU degradation is unacceptable.

Gate 17.5A additionally provides a replaceable `nvidia_deepstream` metadata
adapter, but it does not approve the future profile or install DeepStream. The
selected integration is an independently supervised local service on a
validated loopback endpoint. Requests contain only camera/frame identifiers,
capture time, and source dimensions. Responses contain normalized detections
and anonymous NvDCF tracks. Exact camera/frame/timestamp/model matching prevents
stale overlays; bounded per-camera circuit backoff isolates failures.

```powershell
visionguard-edge doctor --nvidia
```

On non-NVIDIA hosts the expected safe result is NVIDIA unavailable with the
active ONNX/CPU provider when a valid existing model is configured. A physical
GPU, supported DeepStream/TensorRT versions, a licensed TAO model, engine
integrity, camera capacity, FP16/INT8 behavior, and soak/latency evidence remain
Gate 17.5B acceptance work.

List the compiled profiles without pairing:

```powershell
visionguard-edge hardware-profiles
```

## Resource protection

The runtime enforces:

- active-stream, pending-camera, inference-worker, per-model concurrency, frame age, and frame-byte limits;
- an explicit per-model ONNX CUDA arena cap via `EDGE_AGENT_ONNX_GPU_MEMORY_LIMIT_BYTES`; deployment-intended CUDA configuration requires it;
- SQLite WAL and journal limits, an outbox event cap, an outbox byte cap, and bounded delivery batches;
- media byte, file-count, and free-disk-reserve limits;
- snapshot-only evidence in this implementation; it does not fabricate clips or continuously record video;
- deterministic SHA-256 media filenames safe on Windows and atomic writes;
- sent-row retention and orphan-media cleanup primitives;
- JSON log redaction for RTSP URLs and common secret fields, message truncation, and repeated-message suppression.

When local event/media capacity is exhausted, new evidence is rejected safely and counted as a resource drop. Existing queued evidence is retained. Operators must alert on resource drops, outbox age/depth, disk reserve, scheduler capacity drops, inference failures, reconnects, and leaked processes.

## Offline operation and idempotency

During a cloud outage:

1. Camera capture and local inference continue from cached configuration.
2. Confirmed events enter the local bounded outbox.
3. Event media remains inside the bounded media store.
4. Delivery failures do not stop capture or inference.
5. On recovery, the uploader first resolves the cloud event using the stable Edge event ID, persists the returned cloud ID, and resumes incomplete media stages.
6. Successfully delivered local media is removed and sent rows are retained briefly for audit/debugging before pruning.

The event API provides event-level idempotency. Media stages are checkpointed, but there is still a small crash window between remote media completion and the local checkpoint; storage-side upload idempotency remains production MLOps/backend work.

## Security verification

- Camera credentials use the existing AES-256-GCM local store. Overwriting a camera credential creates a new nonce; credentials and RTSP URLs are never included in camera health or cloud configuration.
- Device credential rotation is controlled by the authenticated backend lifecycle. Rotating the local camera-store master key as one atomic fleet operation is not implemented.
- Production configuration rejects enabled ONNX model paths that lack an expected SHA-256. Every load verifies the configured checksum before session creation.
- Provider failures expose safe provider names and state, not model paths or runtime exception details.
- Configuration is authenticated over the existing device API and written atomically. Detached/signed configuration envelopes are not currently supported, so signed config verification is a production blocker for deployments that require it.

## Opt-in soak test

The soak command uses configured real local cameras and therefore requires explicit confirmation:

```powershell
visionguard-edge soak-test --camera-count 1 --duration-seconds 3600 --output reports/soak-1.json --confirm-opt-in
visionguard-edge soak-test --camera-count 4 --duration-seconds 86400 --output reports/soak-4-24h.json --confirm-opt-in
visionguard-edge soak-test --camera-count 8 --duration-seconds 86400 --output reports/soak-8-24h.json --confirm-opt-in
```

The command refuses a camera count above the profile ceiling or above the number of configured cameras. It records only measured values: duration, uptime, reconnects, RSS start/final/peak/growth, scheduler drops, inference and event latency, process CPU, NVIDIA utilization when `nvidia-smi` exists, outbox backlog, inference failures, and process/thread leaks. Missing GPU telemetry is `null`, never estimated.

A short synthetic scheduler test is useful for deterministic correctness but is not a multi-camera RTSP benchmark. Production acceptance requires real 1/4/8-camera reports, including a practical 24-hour run, on every supported customer hardware class.

## Deployment gates

Do not approve a hardware/model/camera combination until all of the following are recorded:

- licensed model artifacts and SHA-256 values;
- the provider actually selected after warm-up;
- real-camera 1/4/8 capacity and 24-hour soak evidence as applicable;
- no upward memory trend outside an agreed envelope;
- zero leaked FFmpeg/capture workers after shutdown and reconnect cycling;
- bounded outbox/media behavior through a forced cloud outage and recovery;
- measured inference/event latency within the safety-pack requirement;
- acceptable dropped-frame and reconnect rates;
- log review confirming no secret or RTSP URL exposure;
- alerting for resource drops, disk reserve, outbox backlog/age, provider fallback, and process leaks.

No production capacity or soak result is claimed by this document.
