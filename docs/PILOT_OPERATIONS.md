# Vision OS Customer Pilot Operations

## Purpose

This operating contract supports one measurable customer pilot per organization. It does not seed customers, usage, events, testimonials, revenue, or conversion. Every displayed value is derived from persisted tenant data; unavailable telemetry remains `null` and the UI renders it as `Not measured`.

## Pilot workspace

An owner or administrator records:

- one tenant organization;
- one site;
- one paired, non-revoked Edge Agent;
- two to five enabled cameras attached to that site and Edge Agent;
- one or more active responsible operators;
- enabled detection packs;
- snapshot, clip, and metadata retention;
- notification channels and response target;
- start and end dates;
- recorded hardware;
- known limitations and conversion state.

The database permits one pilot workspace per organization. Pilot cameras and operators are explicit join rows rather than inferred from all tenant resources. The service validates every referenced row against the authenticated `organization_id`.

## Metric contract

Only `data_origin=live` events enter pilot and founder metrics. `demo` and `test` events are excluded.

| Metric | Recorded source | Definition |
| --- | --- | --- |
| Cameras connected | Latest camera state | Enabled pilot cameras currently `online` or `degraded` within the offline threshold |
| Camera uptime | Camera health samples | Time-weighted availability between bounded health samples; unknown gaps are downtime |
| Processing hours | Camera health samples | Sum of measured online/degraded camera time |
| Events detected | Live events | Live pilot-camera events occurring in the selected range |
| Events reviewed | Structured event feedback | Distinct live events with feedback recorded in the range |
| Correct detections | `correct` feedback | Distinct live events marked correct |
| False positives | `false_positive` feedback | Distinct live events marked false positive |
| Wrong counts | `wrong_count` feedback | Distinct live events marked with an incorrect count |
| Missed-event feedback | Pilot missed-event rows | Explicit, anonymous reports for events the system did not create |
| Average response time | Event actions | Mean time from occurrence to first acknowledge, resolve, or false-positive action |
| Weekly active operators | Daily activity rows | Distinct responsible operators active in the last seven days of the selected range |
| Event-resolution time | Event actions | Mean time from occurrence to resolution or false-positive action |
| Copilot summaries | Audit log | Count of persisted summary-generation actions for live pilot events |
| Edge Agent uptime | Heartbeat history | Time-weighted availability between bounded heartbeat samples |
| False alerts per camera-day | Live feedback and processing | False-positive live events divided by measured processing camera-days |
| Count MAE | Measured model reports | Most recent applicable measured count MAE; never derived from invented labels |

Metric ranges are clamped to the pilot dates and limited to 366 days. A start at or after the end is rejected. Reports document measurement notes so operators can distinguish zero from unavailable.

## Pilot dashboard and report

Customer routes:

- `GET /api/v1/pilot/dashboard`
- `GET /api/v1/pilot/report`
- `GET /api/v1/pilot/report.csv`

The dashboard exposes connected cameras, processing hours, verified events, false alerts per camera-day, response time, uptime, weekly active operators, pack usage, and deterministic pilot health.

The CSV report contains scope, dates, packs, recorded hardware, measured outcomes, operator feedback, limitations, and the next recommended deployment step. The report service reads stored data directly. Ollama and Copilot are not used to calculate or fill metrics.

## Guided onboarding

`GET /api/v1/pilot/onboarding` derives completion for organization, site, paired Edge Agent, camera metadata, zones, detection packs, alert rules, and the first verified live event. Two steps require explicit audited owner/admin attestation:

1. camera credentials were stored in the encrypted local Edge credential store;
2. the local stream probe completed successfully.

No RTSP URL, username, password, or local credential is accepted by the pilot API.

## Demo isolation

Demo is a separate, conspicuously labelled lane:

- the backend accepts only asset IDs in `BACKEND_APPROVED_DEMO_ASSET_IDS`;
- the browser creates a tenant-scoped Demo session for a pilot camera;
- the paired Edge Agent submits through `/api/v1/edge/demo-sessions/{session_id}/events`;
- the Edge manifest requires a licence, approval reference, local video SHA-256, and bounded annotated events;
- all manifest files must stay in one local directory;
- only approved snapshots and short clips may use the event media pipeline;
- continuous video is never uploaded;
- Demo events cannot create notification evaluations;
- Demo events are excluded from live event lists, pilot metrics, founder metrics, and model feedback aggregates;
- reset archives only events belonging to that Demo session and records the action in the audit log.

Manifest format:

```json
{
  "version": 1,
  "asset_id": "the-configured-approved-id",
  "video_path": "approved-local-video.mp4",
  "video_sha256": "64-lowercase-hex-characters",
  "license": "Documented footage licence",
  "approval_reference": "Internal approval record",
  "events": [
    {
      "offset_seconds": 2.5,
      "event_type": "person",
      "confidence": 0.88,
      "person_count": 3,
      "vehicle_count": 2,
      "detection_pack": "person_counting",
      "model_version": "documented-model-version",
      "snapshot_path": "event-snapshot.jpg",
      "clip_path": "event-clip.mp4"
    }
  ]
}
```

The confidence value is a model-specific score, not a calibrated probability. The Edge command requires explicit approval confirmation:

```powershell
uv run visionguard-edge run-demo `
  --session-id <demo-session-uuid> `
  --camera-id <pilot-camera-uuid> `
  --manifest C:\approved-demo\manifest.json `
  --confirm-approved-local-asset
```

The Demo page supports counts, event acknowledgement, structured feedback, resolution, media evidence, and an advisory Copilot summary. Demo feedback is retained for the Demo workflow but does not affect production model performance.

## Founder metrics

`GET /api/v1/internal/founder-metrics` is disabled by default. Enabling it requires:

- `BACKEND_FOUNDER_METRICS_ENABLED=true`;
- the signed-in email in `BACKEND_FOUNDER_METRICS_EMAILS`.

Unauthorized callers receive `404`, and the route is not linked from customer navigation. It returns measured aggregate organizations, active pilots, connected cameras, weekly processing hours, weekly active users, verified events, false alerts, and conversion-state distribution. It does not return customer names, video identities, revenue, or invented values.

## Operational limitations

- A real customer pilot still requires approved footage, written data-processing terms, responsible operators, escalation contacts, and notification-delivery verification.
- Uptime and processing hours are unavailable until sufficient camera health and Edge heartbeat history exists.
- A correct-feedback label is operator evidence, not independently adjudicated ground truth.
- Demo manifests replay approved annotations; they do not replace real-world detector evaluation.
- Pilot readiness does not establish detection-pack production readiness. Each pack still requires licensed annotated real-world evaluation on target cameras and hardware.
