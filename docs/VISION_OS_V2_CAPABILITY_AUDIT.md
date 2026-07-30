# Vision OS V2 Capability Audit

**Gate:** Vision OS V2 Gate 1 - Product Truth and Platform Contracts  
**Audit date:** 29 July 2026  
**Branch inspected:** `feat/phase-10a-ai-inference-foundation`  
**Status:** Gate 1 acceptance closed; not a production-readiness certificate

Coram AI is used only as a product-category benchmark. Vision OS does not copy its
branding, interface, content, code, or claims. This audit describes what the current
repository and current host can actually support.

## State Definitions

Every capability below uses one of the required states:

- **IMPLEMENTED** - a real source path and product contract exist with automated
  coverage. This does not by itself prove field accuracy, scale, or production readiness.
- **PARTIAL** - real components exist, but the workflow, acceptance evidence, or both
  are incomplete. Contract-only foundations are classified as PARTIAL.
- **SIMULATED** - a deliberately isolated demo or test path exists. It is not customer,
  model, hardware, or production evidence.
- **ABSENT** - no supported implementation exists in this repository.
- **BLOCKED** - the repository may contain a path or gate, but present hardware,
  configuration, licensed assets, or external runtime prevents truthful execution.

## Preflight Evidence

| Check | Evidence captured | Result |
| --- | --- | --- |
| Git state | `git branch --show-current`, `git status --short`, `git diff --cached --name-only` | Branch above; a large pre-existing dirty worktree was preserved; index was empty at audit time. |
| Repository layout | `backend/`, `frontend/`, `edge-agent/`, `infra/`, `docs/`, root Compose files | Hybrid Edge-cloud architecture is present. |
| Canonical instructions | `AGENTS.md`, `docs/MVP_SCOPE.md`, `docs/ARCHITECTURE_V1.md`, `docs/API_CONVENTIONS.md`, `docs/SECURITY_RULES.md`, `docs/IMPLEMENTATION_CHECKLIST.md` | Read before Gate 1 edits. |
| Existing API surface | FastAPI `app.openapi()` | 85 paths and 181 component schemas before any future V2 operational routes. |
| Video tools | `ffmpeg -version`, `ffprobe -version` | FFmpeg/FFprobe 8.1.2 available on the current host. |
| Docker runtime | `docker version`, isolated Compose PostgreSQL acceptance, bounded two-stream MediaMTX run | Docker CLI/server 29.6.1 was available. Gate 2A executed two generated H.264 RTSP streams through real FFmpeg/MediaMTX and the Edge recorder; this remains synthetic laboratory evidence. |
| Current detector | `visionguard-edge doctor --nvidia --openvino` | Provider unavailable because no approved model is configured; Edge device is not paired and the backend is unreachable from the current doctor run. |
| Intel provider | same doctor command | OpenVINO 2026.2.1 sees CPU, Intel Arc GPU and NPU, but no current model is configured. |
| NVIDIA provider | `nvidia-smi` and doctor output | `nvidia-smi`, CUDA, TensorRT, DeepStream and NVIDIA Container Toolkit are unavailable on this host. |

Sensitive local credential paths emitted by diagnostic tools are deliberately omitted.
No RTSP URL, credential, frame, tensor, model weight, or local evaluation artifact is
included in this document.

## Capability Truth Matrix

| Capability | State | Evidence | Truth boundary / missing proof |
| --- | --- | --- | --- |
| Organizations, users and RBAC | **IMPLEMENTED** | `backend/app/db/models/organization.py`, `user.py`, `staff_invitation.py`; auth, organization and staff routes; authorization tests | Deployment security and full audit coverage still require environment acceptance. |
| Sites and camera hierarchy | **PARTIAL** | Existing `sites` table and camera `site_id`; Gate 1 hierarchy models/schemas/migration under `backend/app/db/models/platform_hierarchy.py` and `backend/app/api/schemas/v2_hierarchy.py` | Building/floor/area contracts have no operational V2 service, route, or UI in this gate. |
| Camera and zone management | **IMPLEMENTED** | `/api/v1/cameras`, nested zone routes, camera health route; `backend/app/services/cameras.py`; camera/zone tests | Camera credentials remain Edge-local and are not returned by cloud APIs. |
| RTSP ingestion | **PARTIAL** | `edge-agent/src/visionguard_edge/rtsp.py`, `streams.py`, `multi_camera.py`; FFmpeg lifecycle tests; Gate 2A two-stream MediaMTX acceptance | Real synthetic RTSP ingestion is accepted only for a bounded local laboratory run. Customer-camera codecs, networks, credentials, restart behavior and soak remain unaccepted. |
| Recording and retention | **PARTIAL** | Gate 2A per-camera FFmpeg recorder, SQLite segment/gap catalogue, startup reconciliation, retention worker, metadata outbox, Edge-authenticated cloud ingestion, PostgreSQL migration and bounded MediaMTX evidence | The laboratory run is synthetic and minutes long. Target-camera bitrate/capacity, 24-hour multi-camera soak, encryption-at-rest deployment policy, power-loss behavior and production operations remain unaccepted. |
| Timeline availability and playback | **PARTIAL** | Gate 2B timeline service, playback-job schema, Edge media-job APIs, Edge FFmpeg packaging utility and `/recordings` workspace | No accepted long-running Edge worker, object-storage upload-to-browser playback, revocation drill, network outage recovery, multi-camera benchmark or production playback acceptance. |
| Clip export and evidence archive | **PARTIAL** | Existing event media authorization, Gate 1 clip/export/evidence contracts and Gate 2B evidence archive metadata API | No accepted segment-boundary clip extraction worker, archive-media immutability flow, revocable delivery service, sharing workflow or deletion/recovery acceptance. |
| Structured and natural-language search | **PARTIAL** | Gate 1 search job/result schemas and additive tables | No search route, executor, metadata index, natural-language filter compiler, or cross-camera search exists. Identity, face and plate terms are rejected by V2 contracts. |
| Detection and monitoring agents | **PARTIAL** | Local detector/provider contracts, person/vehicle rule modules, Phase 17 tracker/counter; Gate 1 monitoring-agent contracts | Current model is unavailable; no general agent deployment service; PPE, helmet, fight, fire, smoke, fall and weapon packs lack licensed real-world acceptance. |
| Incidents and cases | **PARTIAL** | Existing event lifecycle; Gate 1 incident/evidence tables and typed contracts | No incident/case route, assignment/collaboration/SLA/report service, or operational evidence archive. |
| Notifications | **IMPLEMENTED** | Alert-rule, notification and delivery routes/services/workers/tests | Provider credentials and real delivery reliability must be accepted per deployment. |
| Edge health and offline operation | **PARTIAL** | Pairing, heartbeat/config routes; SQLite WAL event outbox, cached configuration and retry tests | Current device is unpaired; long-duration real cloud-outage recovery and multi-camera soak remain unaccepted. |
| Runtime and provider telemetry | **PARTIAL** | Safe provider status, scheduler/drop/latency metrics and Gate 1 telemetry contract | No durable V2 telemetry ingestion/query route; no accepted hardware dashboard or Intel GPU utilization measurement. |
| NVIDIA inference | **BLOCKED** | Provider boundary, capability diagnostics and loopback metadata adapter exist | No NVIDIA GPU, CUDA/TensorRT/DeepStream runtime, engine, model or physical benchmark. Do not claim NVIDIA execution. |
| TensorRT / DeepStream | **BLOCKED** | Configuration and metadata contracts only | No supported DeepStream deployment or TensorRT engine loading was executed on this host. |
| NvDCF | **BLOCKED** | `detection/nvdcf.py` adapts externally produced track metadata | No NvDCF runtime or tuning was executed; the adapter is not an NvDCF implementation. |
| Intel OpenVINO execution | **PARTIAL** | Native OpenVINO provider, provider selection and dated ignored local runtime reports | Current model is absent; existing reports have no ground truth and prove neither counting accuracy nor production capacity. |
| Live video walls | **ABSENT** | No supported cloud/live-wall transport or component | The local `/demo` analyzer is not a remote VMS live wall. |
| Access control | **ABSENT** | No native access-control domain/service found | Explicitly outside Gate 1 scope. |
| Emergency response | **ABSENT** | No emergency-response domain/service found | Explicitly outside Gate 1 scope. |
| Visitor management | **ABSENT** | No visitor domain/service found | Explicitly outside Gate 1 scope. |
| Simulated event workflow | **SIMULATED** | `/api/v1/pilot/simulate-event`, demo-session paths and deterministic fixtures | Validates product plumbing only; excluded from customer and model-performance evidence. |
| Legacy Copilot summaries | **PARTIAL** | Existing Ollama advisory route `/api/v1/events/{event_id}/copilot-summary` and separate legacy Gemini snapshot service | Neither path is the permission-aware, source-cited V2 Copilot contract; generated text is advisory and cannot create critical alerts. |
| V2 permission-aware Copilot | **ABSENT** | Phase 18 contracts remain planned | No governed tool layer, provider abstraction, source citations, or accepted media-consent path. |

## Detector, Tracker and Provider Wiring

- `ObjectDetector` and `DetectorProvider` are vendor-neutral contracts in
  `edge-agent/src/visionguard_edge/detection/contracts.py`.
- Provider selection is in `edge-agent/src/visionguard_edge/detectors/factory.py`.
- ONNX Runtime, native OpenVINO and a local DeepStream metadata client boundary are
  present. Current execution is **BLOCKED** until an approved checksum-validated model
  is configured.
- Tracker instances are created per camera. The repository tracker uses greedy IoU
  association and is described as ByteTrack-compatible; it is not full ByteTrack,
  ReID, or NvDCF.
- `edge-agent/src/visionguard_edge/scheduling.py` implements a bounded latest-frame
  queue, stale-frame dropping, per-camera exclusion and failure isolation.
- Phase 17 counters are anonymous and local. They do not identify people or vehicles.

## API and Contract Boundary

Existing organization, staff, camera, zone, Edge, event, alert, notification, model
registry, pilot, metrics and realtime routes remain unchanged. Gate 1 adds component
schemas and additive database contracts only. It deliberately exposes no operational
recording, timeline, clip-export, search, monitoring-agent, incident, evidence or V2
telemetry route.

Future services must derive `organization_id` from authenticated staff or Edge context,
validate ownership for every referenced site/camera/zone/resource, return `404` across
tenant boundaries, emit audit records for writes, and use bounded cursor pagination.

## Unsupported Claims Frozen by Gate 1

The active product and canonical documentation must not claim:

- production or pilot readiness;
- Coram feature parity;
- guaranteed accuracy, calibrated probability, latency, compliance or reliability;
- active NVIDIA, TensorRT, DeepStream or NvDCF execution;
- reliable production fight, firearm, fire, smoke, fall, PPE or helmet detection;
- facial recognition, biometric identity, licence-plate recognition, or identity search;
- rolling recording, timeline playback, remote live video, clip extraction/sharing,
  natural-language search, cross-camera search, or evidence archive as operational;
- customer, revenue, usage, false-alert, capacity or performance values not derived
  from real accepted evidence.

Detector confidence remains a model-specific score, not a calibrated probability.
All safety events require appropriate human review.

## Gate 1 Validation Evidence

| Surface | Command/check | Result |
| --- | --- | --- |
| Backend tests | `.venv\Scripts\pytest.exe tests -p no:cacheprovider` | 156 passed, 1 opt-in PostgreSQL test skipped; 21 deprecation warnings. The PostgreSQL test passed separately against PostgreSQL 16.14. |
| Backend quality | Ruff check, Ruff format check, strict MyPy | Passed; MyPy checked 117 source files. |
| Contract/OpenAPI | `test_v2_platform_contracts.py`, `test_v2_openapi_contracts.py` | Contract/component examples and reserved-route boundary passed. Live OpenAPI remains 85 paths and 181 schemas; no reserved V2 operational route is exposed. |
| Migration | migration tests, isolated PostgreSQL acceptance and `alembic heads` | PostgreSQL 16.14 full upgrade to `20260729_02`, V2 downgrade/re-upgrade, legacy-row preservation, ownership, foreign-key, uniqueness, index and evidence-reference checks passed. One Alembic head: `20260729_02`. |
| Frontend tests | `npm test -- --run` | 26 passed across 14 files; one existing jsdom canvas diagnostic is non-fatal. |
| Frontend quality/build | ESLint, TypeScript, Prettier, `next build` | Passed; one existing `<img>` optimization warning. Production build generated 27 routes. |
| Frontend E2E | `npm run test:e2e` | 8 authenticated Chromium scenarios passed using Playwright 1.62.0 and its declared Chromium 151.0.7922.34 build. Coverage includes supported alert-rule types, disabled legacy unsupported rules, claim freezes, viewer RBAC and supported navigation workflows. |
| Local demo page | `GET http://127.0.0.1:3000/demo` | HTTP 200 after the production build; this proves page availability, not detector/model readiness. |
| Edge tests | `.venv\Scripts\pytest.exe tests -p no:cacheprovider` | 168 passed, 2 physical-provider tests skipped. No NVIDIA execution was simulated. |
| Edge quality | Ruff check, Ruff format check and strict MyPy | Passed; all 87 Python files are Ruff-formatted and MyPy checked 54 source files. The requested formatting closure was mechanical and did not intentionally change detector behavior. |
| Compose syntax | root and RTSP-test `docker compose ... config --quiet` | Passed as syntax validation only. The pre-existing RTSP-test network modification remains preserved and unaccepted at runtime. |
| Git integrity | `git diff --check`, `git diff --cached --check` | Passed; index remains empty. |

## Closure Command Record

Sensitive values are intentionally omitted. The PostgreSQL DSN referenced below pointed
only to the disposable database named `visionos_gate1_acceptance` on localhost.

```powershell
# backend/
.venv\Scripts\ruff.exe check app tests
.venv\Scripts\ruff.exe format --check app tests
.venv\Scripts\mypy.exe --strict app
.venv\Scripts\pytest.exe tests -p no:cacheprovider --basetemp C:\tmp\visionos-backend-acceptance-pytest
$env:VISIONOS_POSTGRES_ACCEPTANCE_URL='<isolated local PostgreSQL DSN>'
.venv\Scripts\pytest.exe tests/test_v2_postgresql_acceptance.py -p no:cacheprovider --basetemp C:\tmp\visionos-postgres-acceptance-pytest -vv
.venv\Scripts\pytest.exe tests/test_v2_openapi_contracts.py -p no:cacheprovider
.venv\Scripts\alembic.exe heads

# frontend/
npm run format:check
npm run lint
npm run typecheck
npm test -- --run
npm run build
npx playwright install chromium
npm run test:e2e
Invoke-WebRequest -UseBasicParsing http://127.0.0.1:3000/demo

# edge-agent/
.venv\Scripts\ruff.exe check src tests
.venv\Scripts\ruff.exe format --check src tests
.venv\Scripts\mypy.exe --strict src
.venv\Scripts\pytest.exe tests -p no:cacheprovider

# repository root
docker compose config --quiet
docker compose -f edge-agent/docker-compose.rtsp-test.yml config --quiet
git diff --check
git diff --cached --check
git diff --cached --name-only
```

Observed versions were PostgreSQL `16.14`, Playwright `1.62.0` and the declared
Playwright Chromium build `151.0.7922.34`. The browser install command installed only
that repository-declared Chromium dependency. Compose commands above were syntax checks;
they were not MediaMTX/RTSP runtime acceptance.

## Gate 1 Acceptance Closure

The Gate 1 contract, migration, claim-freeze and authenticated-browser acceptance
requirements are closed on the current working tree. The isolated PostgreSQL database
and browser users were disposable acceptance resources and do not represent customer
data. No production database was reset or modified.

The following items remain mandatory, but they are not Gate 1 blockers:

- Gate 2: Gate 2A rolling recording, segment catalogue and retention foundations now
  have bounded synthetic Docker/MediaMTX evidence; target-camera soak, timeline/playback,
  thumbnails, clip export/archive, live walls,
  multi-site permissions, outage recovery and multi-camera soak.
- Later AI/provider acceptance: an approved checksum-validated detector model, licensed
  annotated evaluation, accepted Intel performance, and real NVIDIA
  CUDA/TensorRT/DeepStream/NvDCF execution on compatible hardware.
- Later platform gates: operational search, monitoring-agent deployment, incidents and
  durable runtime telemetry services.

This Gate 1 audit is a product-truth foundation. It is not evidence that Vision OS is
pilot-ready or production-ready.

