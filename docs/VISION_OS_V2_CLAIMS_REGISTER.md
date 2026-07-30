# Vision OS V2 Claims Register

**Gate:** Vision OS V2 Gate 1  
**Review date:** 29 July 2026  
**Purpose:** Prevent product, UI and documentation language from exceeding runtime evidence

This register controls active product claims. Historical documents may retain obsolete
examples only when a prominent superseded notice makes clear that they are not current
features, commitments, prices, accuracy results, provider results, or launch evidence.
No unsupported feature is replaced with a mock.

## Claim Policy

A claim may be active only when all required implementation, authorization, real runtime,
licensed evaluation and operational evidence exists. Config files, schemas, inactive
code, unit-test fixtures, demo sessions and provider names are not execution proof.

Required wording for detector scores:

> The local detector reported confidence 0.88. This is a model-specific score and does
> not guarantee real-world accuracy.

Safety and compliance events require human verification. Generated Copilot text is
asynchronous and advisory and cannot delay or create a critical safety alert.

## Active Claim Corrections

| ID | Source | Unsupported or ambiguous claim found | Gate 1 action | Evidence required before restoration |
| --- | --- | --- | --- | --- |
| CLM-001 | `frontend/src/components/alert-rules-manager.tsx` | Alert-rule creation exposed fall, fire, smoke and fight as if validated packs were available | Limit selectable rule capabilities to the supported server/runtime set and label unavailable packs; do not create mock detectors | Approved licensed model, temporal/rule implementation, annotated evaluation, false-alert rate, latency and target-camera acceptance for each pack |
| CLM-002 | `frontend/src/components/settings-view.tsx` | Runtime text named YOLOv8/PyTorch without evidence that it is the active configured provider | Replace with provider-neutral wording and current-runtime availability disclosure | Active checksum-validated model/provider telemetry from the target Edge device |
| CLM-003 | `frontend/src/components/settings-view.tsx` | Claimed automatic 30-day FERPA-compliant expiration | State that retention is a configured policy and that deletion/compliance acceptance is not implemented | Operational retention worker, deletion audit, deployment policy and legal/compliance review |
| CLM-004 | pilot/settings UI | NVIDIA CUDA appeared as an accepted hardware capability | Label it optional and unvalidated; do not infer execution from selected configuration | NVIDIA host, CUDA/TensorRT/DeepStream installation, approved engine/model, strict execution and target-hardware benchmark |
| CLM-005 | `frontend/src/components/event-detail-view.tsx` | â€œCalibrated Confidence Noticeâ€ implied detector calibration | Rename to model-score/confidence notice and preserve the mandatory non-probability disclosure | Formal calibration study on licensed representative data and documented calibration/version controls |
| CLM-006 | event detail Copilot panel | Generated assessment lacked a fixed advisory boundary | Add visible wording that the summary is advisory, may be incomplete, and does not change the event record | Permission-aware V2 Copilot, source citations, provider governance, consent and acceptance tests |
| CLM-007 | `frontend/src/components/camera-live-workspace.tsx` | Percentage labels could be read as accuracy/probability | Keep model-specific score wording adjacent to overlays | Licensed annotated evaluation and, if claimed, a separate calibration study |
| CLM-008 | `frontend/src/components/events-manager.tsx` | Feedback text implied it automatically improves model accuracy | Describe feedback as operator review data; do not promise retraining or improvement | Controlled labelled-data governance, training/evaluation pipeline, rollout comparison and approved release evidence |
| CLM-009 | `frontend/src/components/events-manager.tsx` | Event feed language implied complete real-time and historical Edge intelligence | Describe only fetched event records and current WebSocket behavior | Accepted offline synchronization, historical aggregation completeness and end-to-end event-latency measurement |
| CLM-010 | `frontend/src/components/onboarding-checklist.tsx` | Checklist completion implied readiness for a live pilot | State that checklist completion does not establish pilot or production readiness | Real camera/model validation, security acceptance, soak, operator runbook and explicit pilot approval |
| CLM-011 | `README.md` | Earlier overview understated Edge AI integration while other pages overstated readiness | Describe the real local foundations and explicitly deny configured-model, accuracy and production claims | Update only when runtime evidence changes |
| CLM-012 | `docs/ARCHITECTURE_V1.md`, `docs/EDGE_AI_ARCHITECTURE.md`, `docs/PRODUCTION_EDGE_DEPLOYMENT.md` | NVIDIA/CUDA wording could be read as an active production path | Mark NVIDIA as optional/unvalidated and deployment commands as target runbook, not acceptance evidence | Same evidence as CLM-004 plus soak and failure isolation |
| CLM-013 | `docs/NVIDIA_VIDEO_AI_AND_COPILOT.md` | Architecture proposal could imply working TensorRT, DeepStream, NvDCF or V2 Copilot | Mark NVIDIA blocked on this host; distinguish metadata adapters and legacy Ollama/Gemini from V2 Copilot | Real supported NVIDIA execution; separately accepted V2 Copilot contracts and runtime |
| CLM-014 | `docs/OPENVINO_RUNTIME.md`, `docs/LOCAL_VIDEO_CAMERA_TESTING.md`, `docs/PHASE_17_MULTICLASS_COUNTING.md` and checklist | Dated local latency observations could be read as current configuration, accuracy or capacity evidence | Preserve as dated local runtime observations only; record that current model is unavailable and ground truth is absent | Repeatable current model run, licensed annotations, accuracy/counting results and target-hardware soak |
| CLM-015 | active docs and UI | Rolling recording, timeline, playback, clip export/archive/sharing or live walls could be inferred from schemas/event snapshots | Gate 2A may be described as an Edge-local recorder/catalogue/retention foundation with bounded synthetic MediaMTX evidence. Gate 2B may be described only as a timeline/playback/thumbnail/evidence implementation foundation until real Edge packaging, object-storage upload, browser playback, revocation and recovery acceptance pass. Live walls remain planned. | Target-camera recorder soak and capacity evidence; separately accepted playback, thumbnail, export/archive, revocation, outage recovery and authorization gates |
| CLM-016 | active docs and UI | Structured/natural-language or cross-camera search could be inferred from V2 schemas | Label schemas as contract-only; prohibit identity, face and plate queries | Authenticated search services, evidence index, safe interpreted-filter review, licensed evaluation and authorization tests |
| CLM-017 | active docs and UI | Fight, firearm, fire, smoke, fall, PPE and helmet modules/types could be mistaken for validated detectors | Disable active selection or mark unavailable; retain dormant code only as experimental/contract evidence | Separately approved model/licence and real-world annotated evaluation for each pack |
| CLM-018 | legacy/current Copilot docs | â€œNo Geminiâ€ contradicted an existing legacy Gemini snapshot service; other wording implied a governed V2 Copilot | Document both legacy Ollama and Gemini paths as PARTIAL, separate from absent V2 Copilot | Phase 18 permission/tool/provider/source/consent gates |
| CLM-019 | pilot/demo pages | Demo or checklist data could appear to be customer usage | Keep Demo labelling and exclude simulated sessions from pilot/founder/customer metrics | Only recorded, tenant-scoped real pilot data may be reported |
| CLM-020 | all active surfaces | Generic accuracy, latency, compliance, reliability, capacity, customer, revenue or usage percentages without current evidence | Remove or qualify; do not invent replacements | Versioned report containing method, dataset/source, time range, sample size, hardware, model and limitations |

## Historical Planning Documents Frozen

The following files contain extensive aspirational fights/fire/fall/weapons, playback,
retention, NVIDIA/TensorRT, throughput, latency, accuracy, compliance and pricing
examples. They are retained for provenance, not implementation truth. Their top notices
point to the canonical Gate 1 audit and contracts:

- `docs/CCCC01_PRD_VisionGuard_AI.md` - status `Historical / Superseded`
- `docs/ccccc02_TRD_VisionGuard_AI.md` - status `Historical / Superseded`
- `docs/04_App_Flow_VisionGuard_AI.md`
- `docs/05_Backend_Schema_VisionGuard_AI.md`
- `docs/06_Implementation_Plan_VisionGuard_AI.md`
- `docs/ccccccccc03_UI_UX_Design_VisionGuard_AI.md`

Individual examples in these files must never be cited as current product behavior.
The historical notices do not validate the claims inside them.

## Provider Claim Register

| Provider claim | Current state | Permitted active wording |
| --- | --- | --- |
| ONNX Runtime CPU | **PARTIAL** | â€œLocal ONNX provider implementation exists; the current approved model is not configured.â€ |
| Intel OpenVINO | **PARTIAL** | â€œThe host exposes OpenVINO devices; current model execution and accuracy are not accepted.â€ |
| NVIDIA CUDA | **BLOCKED** | â€œOptional future/target profile; unavailable on the current host.â€ |
| TensorRT | **BLOCKED** | â€œNo accepted engine or execution evidence.â€ |
| DeepStream | **BLOCKED** | â€œLocal metadata boundary exists; no supported DeepStream process was executed.â€ |
| NvDCF | **BLOCKED** | â€œMetadata adapter only; no NvDCF runtime or tuning was executed.â€ |
| Full ByteTrack/ReID | **ABSENT** | â€œCurrent per-camera tracker uses greedy IoU association and anonymous IDs.â€ |

## Detection-Pack Claim Register

| Detection pack | Current state | UI/product treatment |
| --- | --- | --- |
| Person intrusion/crowd | **PARTIAL** | May be described as an implemented rule foundation; do not claim production accuracy until annotated acceptance. |
| Vehicle/multi-class counting | **PARTIAL** | May be described as local tracking/counting foundation; do not claim accurate counts without Gate 17.4 evidence. |
| Helmet/PPE | **PARTIAL** | Contract/dormant code only; unavailable for validated live alerts. |
| Fight | **PARTIAL** | Experimental temporal/candidate code only; unavailable for confirmed live alerts. |
| Fire/smoke | **PARTIAL** | Rule/model boundary only; unavailable for validated live alerts. |
| Fall | **PARTIAL** | State-machine/pose foundation only; unavailable for validated live alerts. |
| Firearm/weapon | **ABSENT** | Do not expose or claim. |
| Face/identity/biometrics | **ABSENT** | Prohibited for this program. |
| Licence-plate recognition | **ABSENT** | Prohibited for this program. |

`PARTIAL` here is deliberately conservative: source contracts or dormant modules are
not operational capability.

## Unfreeze Procedure

A claim may move out of this register only through a reviewed change that links:

1. implementation and tenant/security tests;
2. provider/model identity, version, SHA-256, licence and supported hardware;
3. licensed representative evaluation data and methodology;
4. real runtime results with no simulated provider substitution;
5. false-alert, missed-event, latency, failure and recovery evidence;
6. operator/human-review requirements and known limitations;
7. updated product wording that exactly matches the accepted scope.

Until those links exist, the capability remains labelled with its current truth state.
## Gate 1 Acceptance Closure

Authenticated Chromium acceptance verified that active product surfaces preserve this
register:

- alert-rule creation exposes only the currently supported person, intrusion and crowd
  types;
- pre-existing unsupported rule types remain visible for record truth but are labelled
  unavailable/unvalidated and cannot be edited or enabled;
- recording remains unavailable in customer UI while the Gate 2A Edge foundation awaits
  target-camera acceptance; timeline, clip sharing and search remain non-operational;
- operational pages do not claim NVIDIA, TensorRT, DeepStream or NvDCF execution;
- viewer UI restrictions are backed by real API authorization failures, not only hidden
  controls.

These checks close the Gate 1 claim-freeze acceptance requirement. They do not unfreeze
any provider, detector, recording, search, accuracy, latency or production-readiness
claim listed above.

