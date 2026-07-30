# Phase 17 — Persistent Multi-Class Detection, Tracking and Counting

Status: Gate 17.1 implemented; Gates 17.2–17.4 are not started.

## Purpose and boundaries

Phase 17 extends the existing Edge intelligence pipeline with anonymous
multi-class occupancy, unique visits, line crossings, and zone entries. It
reuses the production detector, per-camera stream sessions, latest-frame
scheduler, camera configuration sync, and local live workspace. It does not
replace Phase 10, whose purpose and acceptance criteria remain production
person detection for intrusion and crowd rules.

Raw frames, camera credentials, local preview tokens, and RTSP URLs remain on
the Edge Agent. Phase 17 does not introduce face recognition, biometric
identification, licence-plate recognition, or cloud video processing.

## Gate 17.1 architecture

Each configured camera owns:

- its own object tracker and track history;
- its own visible, visit, crossing, and zone-entry state;
- its own confidence, minimum-area, tracker, and inference-FPS settings;
- one pending frame at most in the shared bounded scheduler.

The shared ONNX session is safe to reuse through the existing model worker
limits. Tracker and counting state are never shared between cameras. A newer
frame replaces an older pending frame, and frames older than the configured
maximum age are dropped before inference.

The Phase 17 path runs beside the existing Phase 10 people and vehicle event
rules. It does not change their persistence, cooldown, or event contracts.
Gate 17.1 counters are memory-only and do not enqueue cloud count events.
Privacy-safe aggregate snapshots may accompany the existing camera-health
heartbeat, but they are not a durable count-event or analytics contract.

## Detector and class contract

The documented reference model for prior local validation is Ultralytics YOLOv8n
trained on COCO and exported to ONNX. The current Gate 1 doctor run found no
configured model. The repository does not download weights automatically.

| Property | Gate 17.1 contract |
| --- | --- |
| Architecture | Ultralytics YOLOv8n object detector |
| Model licence | AGPL-3.0 unless an appropriate Ultralytics commercial licence covers deployment |
| Dataset | COCO; public-scene coverage does not establish customer-camera accuracy |
| Runtime | Local ONNX Runtime with CPU, OpenVINO, or CUDA provider selection |
| Input | NCHW RGB tensor at the configured model resolution; current default is 640 × 640 |
| Output | Model detections normalized into class, original model class, score, box, centroid, camera, and frame metadata |
| Native requested classes | person, bicycle, car, motorcycle, bus, truck |
| Unsupported requested class | van |

`van` remains an explicit product class for a future approved model or
documented native mapping. The COCO model does not provide a van class, so
Gate 17.1 never relabels cars, buses, or trucks as vans. The normalized class
and the original model class are both preserved.

Detector confidence is a model-generated score, not a calibrated probability.
Thresholds must be evaluated against properly annotated footage before
customer acceptance.

## Tracking

The existing lightweight ByteTrack-compatible IOU tracker is extended with:

- per-camera ownership;
- tentative and confirmed tracks;
- bounded centroid history;
- class voting followed by class locking;
- person/vehicle compatibility checks;
- configurable missed-frame retention;
- stable anonymous integer track IDs.

This implementation does not identify a person or vehicle. It also does not
use appearance embeddings. Long occlusion, abrupt motion, dense overlap, or a
camera cut may therefore create a new visit or an ID switch. Gate 17.4 must
measure those failure modes.

## Counting semantics

- **Visible occupancy:** confirmed tracks observed in the current frame.
- **Unique visit:** one count when a confirmed track first becomes a visit;
  it is not incremented again while the track remains retained.
- **Line crossing:** a retained track is counted once per configured finite
  line and direction when its bottom-centre trajectory intersects the segment.
- **Zone entry:** a retained track is counted once per configured zone when
  its bottom-centre changes from outside to inside.
- **Frame entry:** a new confirmed track counts only after beginning near a
  frame border and moving into the configured interior.

All counters are separated by camera and normalized class. A temporary missed
detection within the configured timeout does not create another visit.

## Configuration

The cloud stores safe per-camera rules and thresholds only. The Edge config
includes enabled modes, selected classes, per-class confidence and minimum
area, confirmation hits, class-lock hits, lost-track timeout, history bound,
target inference FPS, and display preferences. Credentials and RTSP URLs are
not part of that payload.

CPU development and NVIDIA CUDA profiles remain selectable through the existing
ONNX provider resolver. Selection is configuration policy, not proof that the
provider is present or accepted on the current host; CUDA remains unvalidated here. Gate 17.6 adds a native OpenVINO provider that compiles
the approved local ONNX model explicitly for Intel CPU, GPU, or AUTO and reports
the actual selected device. Strict mode fails closed; normal mode exposes the
OpenVINO GPU to OpenVINO CPU to ONNX CPU fallback path. Gate 17.5A retains the
optional, replaceable DeepStream metadata provider and NvDCF adapter while
preserving the same normalized tracks and authoritative Vision OS counter.
Official production DeepStream deployment, TAO/TensorRT engine loading,
capacity, and benchmarking remain separate acceptance work. GPU execution is
optional, and batch inference remains disabled unless separately benchmarked.

The local analyzer uses one shared detector invocation per frame, one anonymous
ByteTrack-compatible tracker per camera/session, and the canonical Phase 17
counter. RTSP capture has one overwriteable pending-frame slot, so inference
never drains an unbounded stale queue. See `OPENVINO_RUNTIME.md` for the model
audit, configuration, doctor command, fallback policy, and evaluation boundary.

## Acceptance boundary

Gate 17.1 deterministic tests cover stable IDs, 100-frame double-count
prevention, temporary occlusion, expiry and re-entry, native class separation,
class locking, directional line crossing, zone entry, and two-camera
isolation. These tests prove code behavior, not detector accuracy.

Production acceptance still requires Gate 17.4 annotated-video evaluation,
including per-class precision/recall, count error, ID switches, dropped frames,
capture-to-overlay latency, multi-camera throughput, camera-angle differences,
and day/night performance.

## Later gates

- Gate 17.2: durable Edge count-event storage, outbox sync, idempotent cloud
  ingestion, aggregates, tenant isolation, offline recovery, and retry
  deduplication.
- Gate 17.3: organization-scoped real-time occupancy and persisted historical
  analytics in the dashboard.
- Gate 17.4: evaluation CLI, annotated video outputs, JSON reports, accuracy
  metrics, multi-camera benchmarks, and final acceptance.

Starting any later gate requires explicit approval after the preceding gate is
complete and validated.
