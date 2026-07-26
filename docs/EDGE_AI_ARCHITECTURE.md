# VisionGuard Edge AI Architecture

## 1. Edge-only inference

Continuous raw camera streams and video packets are never sent to the cloud or logged. Computer-vision analysis runs on the Edge Agent. The cloud receives only safe event, health, aggregate metric, and bounded evidence contracts.

## 2. Model artifact placement and integrity

Approved ONNX models are placed manually in a protected local model directory. The runtime never downloads weights. Each production model configuration must provide its documented SHA-256, and the file is verified before ONNX session creation. Model weights are not stored in PostgreSQL.

## 3. Hardware provider policy

Set `EDGE_AGENT_HARDWARE_PROFILE` to one of:

- `cpu-development`: CPU execution; GPU is not required.
- `intel-openvino`: OpenVINO with explicit CPU fallback.
- `nvidia-cuda`: CUDA with explicit CPU fallback.
- `nvidia-tensorrt-future`: documented future TensorRT/DeepStream path; refused by the current production runtime.

Provider fallback is controlled by `EDGE_AGENT_ALLOW_PROVIDER_FALLBACK`. Models are warmed before accepting scheduled inference. The runtime records selected provider state without exposing model paths. See [Production Multi-Camera Edge Deployment](./PRODUCTION_EDGE_DEPLOYMENT.md).

## 4. Multi-camera execution

RTSP capture is isolated per camera. A shared bounded latest-frame scheduler enforces stream ceilings, camera priority, frame-age and memory limits, inference FPS, worker count, per-model concurrency, and graceful shutdown. Model sessions are shared only behind the detector interfaces and bounded worker policy. Batch inference is off until target-hardware benchmarking approves it.

## 5. Detector extensibility

Object, pose, compliance, and action detectors remain behind their existing interfaces. Scheduling and event delivery do not depend on a detector vendor. Fall, fire/smoke, fight, helmet, people, and vehicle rules keep their own temporal and event contracts; runtime hardening does not alter their thresholds or persistence solely for benchmark results.
