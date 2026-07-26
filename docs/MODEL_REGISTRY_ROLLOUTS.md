# Vision OS Model Registry And Controlled Rollouts

## Status And Scope

This is a post-MVP MLOps control-plane capability. It does not enable a detection pack, download a model, distribute model weights, or change the detector scope in `MVP_SCOPE.md`. Automatic model retraining remains explicitly excluded. The control plane records what has been approved and assigned; local Edge runtime code remains responsible for resolving an approved artifact from a separately controlled artifact store and verifying its SHA-256 before activation.

## Registry Architecture

PostgreSQL stores tenant-scoped, safe metadata only:

- model name, type, semantic or release version, SHA-256, runtime;
- input shape and versioned output contract;
- supported classes, licence, dataset version, evaluation report version;
- target hardware, release status, creator, approver, and timestamps.

Model weights, artifact bytes, filesystem paths, download URLs, credentials, raw tensors, faces, licence plates, and identities are rejected or absent from the schema. Model binaries belong in a signed, access-controlled artifact store outside PostgreSQL. Artifact distribution and signature verification are remaining production MLOps work.

The registry is organization-scoped. The same upstream model may therefore be evaluated and released independently by separate tenants without exposing either tenant's evidence or rollout state.

## Schema

Migration `20260726_02` adds:

| Table | Responsibility |
| --- | --- |
| `sites` | Tenant-owned assignment grouping for cameras. |
| `model_registry_entries` | Safe immutable model identity and current release state. |
| `model_release_transitions` | Append-only state changes and evaluation evidence. |
| `model_deployment_assignments` | Scoped, versioned rollout policy and rollback lineage. |
| `model_performance_reports` | Bounded aggregate evaluation or Edge performance windows. |
| `event_feedback` | One anonymous operator label per user and event, updatable without identities. |

`cameras.site_id` is nullable so existing cameras migrate without an unsafe inferred site.

## Release State Machine

The normal path is:

```text
draft -> evaluated -> shadow -> canary -> approved -> deprecated
   \          \          \         \           \
    +----------+----------+---------+-------------> revoked
```

- Moving to `evaluated` requires an evaluation report version and bounded safe evidence.
- `shadow`, `canary`, and `approved` require recorded evaluation evidence.
- Approval records the approving user and time.
- `deprecated` blocks new assignments while existing assignments can remain operational during a planned migration.
- `revoked` is terminal, deactivates assignments, increments affected Edge configuration revisions, and removes the model from effective Edge configuration.

## Assignment Resolution

Assignments are supported at organization, site, Edge device, and camera scope, always within the authenticated organization. A detection pack has two independent lanes:

- live lane: `active` or `canary`, with precedence camera > Edge device > site > organization;
- shadow lane: the most specific matching shadow assignment, always with live alerts disabled.

A canary assignment must target exactly one camera. Expanding canary coverage is an explicit series of audited assignments, not an implicit percentage rollout. Creating a replacement for the same pack, lane, scope, and target deactivates the former assignment and records `supersedes_assignment_id`.

Rollback creates a new immutable assignment when a same-scope predecessor exists. A first canary or shadow assignment can also be rolled back by deactivating it, revealing any lower-scope fallback. The failed assignment remains historical with the rollback actor and timestamp.

## Edge Configuration Contract

`GET /api/v1/edge/config` includes the effective model assignments for each camera. Each entry contains only registry metadata and policy:

- assignment, model, detection-pack, rollout mode, and alert-enabled flag;
- version, SHA-256, runtime, input shape, output contract, classes;
- licence, dataset/evaluation versions, and target hardware.

The Edge cache rejects a shadow assignment with `alerts_enabled=true` and rejects an active or canary assignment with live alerts disabled. It exposes separate live and shadow lanes so detector runtimes can enforce that only the live lane feeds event outbox and alert rules. The current stream manager does not yet resolve signed registry artifacts or execute arbitrary candidate models; that runtime binding remains explicit production MLOps work rather than an unsafe automatic download.

Camera configuration revisions are incremented for affected devices after assignments, rollback, revocation, and site/camera changes. This lets Edge Agents discover policy changes without continuous polling of a second control channel.

## APIs

Staff endpoints under `/api/v1/model-registry`:

- `GET/POST /sites`
- `GET/POST /models`
- `GET /models/{model_id}`
- `POST /models/{model_id}/transitions`
- `GET/POST /assignments`
- `POST /assignments/{assignment_id}/rollback`
- `GET/POST /performance-reports`
- `GET /dashboard`

Event and Edge endpoints:

- `POST /api/v1/events/{event_id}/feedback`
- `POST /api/v1/edge/model-performance`
- `GET /api/v1/edge/config`

Owner and admin roles manage registry state and assignments. Authenticated staff can read the tenant dashboard. Owner, admin, and operator roles can record event feedback. Edge reports derive organization and device identity from the paired Edge credential.

## Shadow Comparison And Performance

The performance table accepts bounded aggregates for evaluation, shadow, canary, and production windows. `source_report_id` makes Edge retries idempotent within an organization. Shadow and canary reports must name their assignment, and Edge-submitted assignments must be effective for the reporting camera/device.

Supported measured fields include precision, recall, count MAE, false alerts per camera-hour, event delay, inference latency, hardware, camera count, feedback distribution, and regression deltas. Precision and recall require a labelled-sample count. False-alert rate requires camera-hours. Missing data remains `null`; the dashboard renders `Not measured` and never substitutes invented values.

Ground truth and operator feedback are references for aggregate comparison. Raw video, long-term tracking histories, model tensors, and continuous recordings are not part of this API.

## Operator Feedback

The event review control supports:

- correct;
- false positive;
- wrong count;
- missed context;
- wrong event type;
- uncertain;
- poor media;
- model failure.

The backend derives model and assignment identifiers from safe event metadata. Clients cannot submit organization or identity fields. Re-submitting feedback by the same user for the same event updates that label rather than producing duplicate labels. Every change is audited.

## Audit And Security

Audit records cover site creation, model registration, release transitions, assignment creation, rollback, performance evidence, and event feedback. Audit metadata contains safe identifiers and state changes, not model weights, credentials, media, faces, licence plates, or identities.

All registry, transition, assignment, report, site, camera, event, and feedback queries filter by the authenticated organization. Cross-tenant identifiers return not found. Edge identity and organization are server-derived from the paired credential.

## Remaining Production MLOps Work

- Signed model artifact storage, authorization, download, and checksum/signature verification at Edge.
- Artifact compatibility preflight against the concrete Edge runtime and hardware inventory.
- Background rollout orchestration for large camera fleets and progressive canary cohorts.
- Automated rollback recommendations with a mandatory human approval boundary.
- Detector-specific Edge runtime binding and comparison workers that execute live/shadow models, aggregate differences, and never produce shadow alerts.
- Licensed reference datasets and real-world evaluation reports for each detection pack and camera condition.
- Long-window drift monitoring, alert thresholds, and notification routing for regressions.
- Database pagination and retention/rollup policies once registry and report volume exceeds pilot scale.

The current implementation is a controlled registry and policy foundation. It is not evidence that any model or detection pack is production-ready.
