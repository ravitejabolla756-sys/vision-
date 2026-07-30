# Gate 17.6 Intel OpenVINO Runtime

## Scope

Gate 17.6 adds a native, replaceable Intel OpenVINO provider to the existing Vision OS detector contract. It does not replace the ONNX CPU or NVIDIA providers, alter Phase 10 event rules, or send camera data to a cloud video service. RTSP credentials, decoded frames, generated overlays, and evaluation artifacts remain Edge-local.

## Documented reference model audit

| Property | Documented value |
| --- | --- |
| Model | Ultralytics YOLOv8n object detector exported to ONNX |
| Source | Ultralytics YOLOv8 release family; artifact is provisioned locally and never auto-downloaded |
| Licence | AGPL-3.0 by default; a separate Ultralytics Enterprise licence is required where the commercial deployment cannot comply with AGPL-3.0 |
| Dataset | COCO train2017/val2017; broad public imagery, not customer-camera or site-specific validation |
| Supported classes | Native COCO `person`, `bicycle`, `car`, `motorcycle`, `bus`, and `truck`; `van` is explicitly unsupported |
| Input | NCHW RGB float32, 640 x 640, normalized to 0..1 |
| Output | 1 x 84 x 8400 YOLO detections, normalized into the shared Vision OS detection contract |
| Artifact SHA-256 | `c03e8dc50385b49f150a8de1b3fa6f3f8a0ba0ce2a458a353179c084f8012f35` |
| ONNX/OpenVINO | OpenVINO reads the ONNX model directly; optional local IR conversion is supported |
| Target hardware | Intel CPU or Intel GPU. Strict GPU acceptance requires OpenVINO to report the compiled GPU device. |
| Commercial implication | Deploy only after legal confirmation of the applicable Ultralytics licence and all dataset/model notices. |

The repository documents the model but does not include or download arbitrary weights. The model-generated confidence score is not a calibrated probability and does not establish real-world accuracy.

## Configuration

```dotenv
EDGE_AGENT_AI_ENABLED=true
EDGE_DETECTOR_PROVIDER=openvino
EDGE_DETECTOR_STRICT=true
EDGE_OPENVINO_DEVICE=GPU
EDGE_AGENT_AI_MODEL_PATH=C:/vision-os/models/yolov8n.onnx
EDGE_AGENT_AI_MODEL_NAME=yolov8n
EDGE_AGENT_AI_MODEL_SHA256=c03e8dc50385b49f150a8de1b3fa6f3f8a0ba0ce2a458a353179c084f8012f35
EDGE_OPENVINO_MODEL_PRECISION=FP16
EDGE_DETECTION_PROFILE=traffic
```

Strict mode tries only the requested device and fails closed. Normal mode may try OpenVINO GPU, then OpenVINO CPU, then the existing ONNX CPU provider. Every fallback is exposed in provider status; no provider is silently emulated.

Profiles (`standard`, `traffic`, `distant_people`, `indoor`, `custom`) label benchmark/evaluation contexts. They do not secretly lower confidence thresholds or change a fixed-shape model resolution. A different input resolution requires a compatible approved artifact and new evaluation evidence.

## Doctor and lifecycle checks

```powershell
uv run --directory edge-agent visionguard-edge doctor --openvino
uv run --directory edge-agent visionguard-edge local-analyzer
```

`doctor --openvino` reports installed OpenVINO version, available devices, safe device names, requested device, selected provider, model metadata, and an explicit failure reason. It never prints model bytes, camera URLs, or credentials.

The local analyzer remains a blocking service until shutdown. RTSP capture and inference run independently with a single pending latest-frame slot. A new frame overwrites an unprocessed frame, frames older than the configured maximum age are dropped, and capture/inference counters are exposed locally.

## Optional local IR conversion

OpenVINO can compile the approved ONNX artifact directly. If an operator benchmarks an IR artifact, create it outside the repository and record its own SHA-256:

```powershell
edge-agent\.venv\Scripts\ovc.exe edge-agent\models\person-detector.onnx --output_model C:\vision-os\models\yolov8n.xml --compress_to_fp16
```

The XML and BIN files are local model artifacts and must remain ignored. The checksum configured for an IR deployment must match the selected IR artifact, not the source ONNX file.

## Local evaluation

```powershell
uv run --directory edge-agent visionguard-edge evaluate-counting --video C:\approved\road.mp4 --output C:\ignored\gate-17.6\road-openvino-gpu --provider openvino --device GPU --strict-provider --profile traffic --inference-fps 2
```

The evaluator generates an annotated MP4, per-frame CSV track log, and JSON runtime/count report. It records provider, device, model, tracker, sampled FPS, inference latency, frame age, detected classes, unique visits, and line counts. Without licensed annotations, false detections, duplicate-count rate, ID switches, precision, recall, and count error remain `null`; they are never invented.

> **Current verification boundary:** These values are prior local observations from
> ignored local reports, not committed acceptance artifacts. In this Gate 1 audit the
> doctor reported OpenVINO devices available but no configured model; Docker/MediaMTX
> was unavailable. The numbers below are not current-runtime, accuracy, capacity, or
> production evidence.

## Measured development benchmark (2026-07-29)

All clips were sampled at 2 FPS and processed in strict provider mode. `road.mp4` produced 49 sampled frames, `crowded.mp4` 290, and `mall.mp4` 59. The values below are local runtime measurements, not ground-truth accuracy.

| Video | Provider | Device | Average processing FPS | p95 inference ms | Average frame age ms | Dropped offline frames | Confirmed tracks |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: |
| road | ONNX CPU | CPU | 7.513 | 121.74 | 102.346 | 0 | 18 |
| road | OpenVINO CPU | CPU | 7.535 | 141.37 | 109.776 | 0 | 18 |
| road | OpenVINO GPU | GPU.0 | 11.420 | 74.94 | 62.138 | 0 | 18 |
| crowded | ONNX CPU | CPU | 6.132 | 178.32 | 136.932 | 0 | 92 |
| crowded | OpenVINO CPU | CPU | 4.555 | 425.19 | 194.245 | 0 | 92 |
| crowded | OpenVINO GPU | GPU.0 | 12.714 | 70.30 | 60.263 | 0 | 89 |
| mall | ONNX CPU | CPU | 2.032 | 453.35 | 287.206 | 0 | 25 |
| mall | OpenVINO CPU | CPU | 2.595 | 324.79 | 226.122 | 0 | 25 |
| mall | OpenVINO GPU | GPU.0 | 3.528 | 211.56 | 145.040 | 0 | 26 |

A prior local development run streamed `road.mp4` through MediaMTX into `/demo`. It is not current acceptance evidence. During that run, a headless Edge browser displayed the processed RTSP preview with runtime label `Intel OpenVINO GPU`; at capture time the analyzer reported 8 frames received, 8 processed, 0 dropped, 60.14 ms frame age, queue depths 0/0, 2 visible people, and 1 visible vehicle. A longer live-scheduler observation received 29 frames, processed 26, deliberately dropped 2 superseded frames, kept capture queue depth at or below 1, kept metadata queue depth at 0, and observed a maximum frame age of 106.24 ms.

`valid detections`, false detections, ID switches, duplicate-count errors, precision, recall, and count error remain unavailable because these videos do not include licensed annotations. Intel GPU utilization is also unavailable. Process CPU percentages in JSON reports are approximate and normalized across logical CPUs.
## Acceptance limitations

- COCO does not supply a native `van` class.
- IOU-only tracking has no appearance embeddings and can switch IDs after long occlusion or dense overlap.
- A fixed 640 x 640 model may miss small distant people or vehicles.
- Intel GPU utilization is not reported unless an approved local telemetry source is added.
- Runtime performance on local videos is not an accuracy evaluation.
- Production acceptance still requires licensed, manually annotated footage from intended cameras, day/night and occlusion analysis, and false-count/ID-switch measurement.