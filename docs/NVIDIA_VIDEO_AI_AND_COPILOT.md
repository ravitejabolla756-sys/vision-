# NVIDIA Video AI and Vision OS Copilot

Status: Gate 17.5A provider-boundary source exists; Gate 17.5B and Gate 17.5C
remain unimplemented and blocked on approved NVIDIA runtime evidence. A legacy
Ollama summary route and optional Gemini notification enrichment exist, but the
permission-aware V2 Phase 18 Copilot remains unimplemented.

## Deterministic runtime

```text
RTSP camera
  -> edge-only credential resolution
  -> optional local DeepStream process
  -> configured TAO/TensorRT detector (later gate)
  -> NvDCF anonymous metadata
  -> Vision OS normalized tracks
  -> existing unique-visit, line, zone, and event rules
  -> existing bounded outbox
```

Gate 17.5A uses loopback HTTP because it is the least disruptive replaceable
boundary for the current Python Edge Agent and independently supervised
DeepStream process. The request contract has camera ID, frame ID, capture time,
and source dimensions only. It has no frame buffer, RTSP URL, username, or
password. The response is strictly validated, time bounded, model-version
checked, and rejected if it does not match the current frame.

The provider factory supports:

- `EDGE_DETECTOR_PROVIDER=onnx_cpu`
- `EDGE_DETECTOR_PROVIDER=nvidia_deepstream`
- legacy `existing_onnx`, which retains hardware-profile provider resolution

With fallback enabled, unavailable NVIDIA metadata service selects the existing
ONNX detector on CPU when its approved local model exists. If neither provider
is valid, the analyzer remains safely unavailable and health includes the
reason. Health never includes model paths, IPC tokens, RTSP data, or frames.

## Model and class configuration

The foundation accepts model family/version/dataset version, local engine and
TAO export paths, label map, input dimensions, precision, batch size, target
FPS, detection interval, GPU ID, NMS, per-class thresholds, canonical mappings,
NvDCF configuration, loopback endpoint, timeout, stale tolerance, and bounded
backoff.

The target contract is `person`, `bicycle`, `motorcycle`, `scooter`,
`auto_rickshaw`, `car`, `van`, `bus`, `truck`, and `mini_truck`. This is not a
claim that a trained ten-class model exists. The current COCO ONNX detector
reports only person, bicycle, car, motorcycle, bus, and truck. Unknown classes
are reported as unmapped and are never silently converted to car. Original
model class is preserved.

No model was downloaded. TAO exports, TensorRT engines, label maps, NvDCF
configuration, datasets, training output, and local evaluation output remain
outside Git. INT8 shown by the doctor means the local TensorRT toolchain was
found; a usable INT8 engine still requires an approved calibration dataset and
Gate 17.5B validation.

## Capability and validation commands

CPU fallback:

```powershell
$env:EDGE_AGENT_AI_ENABLED = "true"
$env:EDGE_DETECTOR_PROVIDER = "onnx_cpu"
$env:EDGE_AGENT_AI_MODEL_PATH = "C:\vision-os\models\approved.onnx"
$env:EDGE_AGENT_AI_MODEL_SHA256 = "<documented-sha256>"
uv run visionguard-edge doctor --nvidia
uv run pytest tests/test_nvidia_provider.py tests/test_onnx_detector.py
```

Approved NVIDIA host:

```powershell
$env:EDGE_AGENT_AI_ENABLED = "true"
$env:EDGE_DETECTOR_PROVIDER = "nvidia_deepstream"
$env:EDGE_AGENT_NVIDIA_MODEL_VERSION = "<approved-version>"
$env:EDGE_AGENT_DEEPSTREAM_METADATA_ENDPOINT = "http://127.0.0.1:8780"
uv run visionguard-edge doctor --nvidia
$env:VISIONGUARD_RUN_NVIDIA_GPU_TESTS = "1"
uv run pytest -m nvidia_gpu tests/test_nvidia_gpu_integration.py
```

The GPU test is opt-in and must run only where the matching local DeepStream
service, licensed model, drivers, CUDA, and TensorRT versions have been reviewed.

## Planned permission-aware V2 Copilot

```text
Tenant-scoped Vision OS data
  -> authenticated permission-aware tool layer
  -> provider-neutral Copilot service
  -> Gemini first (planned)
  -> grounded answer with sources and time range
```

Gate 17.5A does not implement the permission-aware V2 Copilot. The repository does
contain a separate legacy Ollama event-summary route and optional Gemini snapshot
enrichment used by notification code. Neither path supplies the V2 tool authorization,
source citation, media consent, or provider-governance contract, and neither is
production Copilot evidence. When implemented, Gemini will access data only through
allowlisted authorized tools, never directly through PostgreSQL, and will never
invent or replace authoritative object counts. Selected event media will require
explicit permission and audit; continuous footage remains prohibited.

## Remaining acceptance

Gate 17.5B must deliver an officially supported deployment, artifact integrity,
TAO/TensorRT loading, NvDCF tuning, hardware decode, telemetry, real RTSP soak,
GPU memory, dropped-frame, capacity, and capture-to-overlay latency evidence.
Gate 17.5C requires a properly licensed and camera-separated dataset with
per-class evaluation. No NVIDIA accuracy, production readiness, or capacity
claim is made by Gate 17.5A.
