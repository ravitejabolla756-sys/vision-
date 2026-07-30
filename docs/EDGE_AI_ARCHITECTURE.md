# VisionGuard Edge AI Architecture

## 1. Edge-only inference

Continuous raw camera streams and video packets are never sent to the cloud or logged. Computer-vision analysis runs on the Edge Agent. The cloud receives only safe event, health, aggregate metric, and bounded evidence contracts.

## 2. Model artifact placement and integrity

Approved ONNX models are placed manually in a protected local model directory. The runtime never downloads weights. Each deployment-intended model configuration must provide its documented SHA-256, and the file is verified before ONNX session creation. Model weights are not stored in PostgreSQL. TAO exports, TensorRT engines, label maps, NvDCF configuration, datasets, training output, and evaluation output follow the same local-artifact boundary and are ignored by Git. Gate 17.5A defines their configuration only; Gate 17.5B must add and validate production artifact loading and integrity before deployment.

## 3. Hardware provider policy

Set `EDGE_AGENT_HARDWARE_PROFILE` to one of:

- `cpu-development`: CPU execution; GPU is not required.
- `intel-openvino`: OpenVINO with explicit CPU fallback.
- `nvidia-cuda`: selectable CUDA policy with explicit CPU fallback; unvalidated on the current host.
- `nvidia-tensorrt-future`: capacity policy only; an official production
  TensorRT/DeepStream deployment remains Gate 17.5B.

Provider fallback is controlled by `EDGE_AGENT_ALLOW_PROVIDER_FALLBACK`. Models are warmed before accepting scheduled inference. The runtime records selected provider state without exposing model paths. See [Production Multi-Camera Edge Deployment](./PRODUCTION_EDGE_DEPLOYMENT.md).

Gate 17.5A adds `EDGE_DETECTOR_PROVIDER=onnx_cpu` and
`EDGE_DETECTOR_PROVIDER=nvidia_deepstream`. The NVIDIA option calls a separately
supervised loopback metadata service and converts NvDCF tracks into the same
Vision OS contracts. If that service is unavailable, explicit fallback selects
the existing ONNX/CPU provider when its approved model is present; otherwise
health reports the analyzer unavailable. The active provider is never hidden.

Use `visionguard-edge doctor --nvidia` for secret-free capability evidence.
The command does not establish model accuracy, supported camera capacity, or a
working production DeepStream deployment.

## 4. Multi-camera execution

RTSP capture is isolated per camera. A shared bounded latest-frame scheduler enforces stream ceilings, camera priority, frame-age and memory limits, inference FPS, worker count, per-model concurrency, and graceful shutdown. Model sessions are shared only behind the detector interfaces and bounded worker policy. Batch inference is off until target-hardware benchmarking approves it.

## 5. Detector extensibility

Object, pose, compliance, and action detectors remain behind their existing interfaces. Scheduling and event delivery do not depend on a detector vendor. Fall, fire/smoke, fight, and helmet source modules are contract or experimental code only and are not validated product capabilities. People and vehicle rules retain their own temporal contracts; runtime hardening does not alter thresholds or persistence solely for benchmark results.

## 6. Deterministic intelligence versus Copilot

ONNX, DeepStream, trackers, and Vision OS rules produce deterministic stored
counts and events. Planned Phase 18 generative providers can summarize only
authorized Vision OS tool results and never become the source of numerical
truth. Continuous camera video and credentials are outside the Copilot boundary.
