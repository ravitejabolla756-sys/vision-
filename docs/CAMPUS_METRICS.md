# Anonymous Campus Metrics

Task 7 adds a simulated aggregate-metrics pipeline. It is separate from Events and Health.

## Data Paths

- Events: abnormal situations that require staff review and can trigger notifications.
- Metrics: anonymous numeric counts for occupancy, entries, and exits.
- Health: operational state of Edge devices and cameras.

Metrics never create Events, Notifications, media, or alert-rule evaluations.

## Supported Metrics

- `occupancy`: gauge count for a fixed UTC bucket. `value` is the bucket primary/average gauge, with optional `minimum_value`, `maximum_value`, and `last_value`.
- `entries`: non-negative integer bucket delta for entries into a configured area.
- `exits`: non-negative integer bucket delta for exits from a configured area.

Entries and exits are deltas, not cumulative totals.

## Privacy Boundary

Metric payloads may contain only anonymous aggregate counts, bucket times, camera IDs, optional zone IDs, and safe aggregation metadata. They must not contain names, student IDs, tracking IDs, bounding boxes, raw frames, image/video/base64 data, RTSP URLs, camera credentials, demographic inference, attendance conclusions, or exam-behaviour conclusions.

## Edge Ingestion

Edge Agents submit metrics with their device credential:

```text
POST /api/v1/edge/metrics
```

The backend derives `organization_id` and `edge_device_id` from the authenticated Edge device. Staff cookies cannot submit metrics.

Each item includes:

- `idempotency_key`
- `camera_id`
- optional `zone_id`
- `metric_type`
- UTC `bucket_start`
- `bucket_seconds`
- integer `value`
- optional gauge fields for occupancy only
- `sample_count`

The backend validates camera assignment to the Edge device, zone ownership, supported metric type, bucket alignment, future skew, and ingestion age.

## Idempotency

Edge retries do not double-count. The backend enforces:

- unique idempotency key per Edge device
- logical duplicate protection for device, camera, zone, metric type, bucket start, and bucket duration

Identical retries return `duplicate`. The same idempotency key with a different canonical payload is rejected.

## Staff APIs

All authenticated staff roles can read their own organization's metrics:

```text
GET /api/v1/metrics/current
GET /api/v1/metrics/summary
GET /api/v1/metrics/timeseries
GET /api/v1/metrics/breakdown
```

Queries are bounded by configured range and point limits. Cross-tenant camera or zone filters return not found.

## Aggregation

- Occupancy uses sample-weighted averages, peak values, and latest values.
- Entries and exits use `SUM`.
- Missing buckets are omitted and are not silently converted to zero.
- Daily rollups use the organization's IANA timezone while raw buckets remain UTC.

## Maintenance

Run one deterministic maintenance pass with:

```text
uv run --directory backend visionguard-metrics-worker --once
```

The worker recomputes dirty local days, writes idempotent daily rollups, marks raw buckets as rolled up, and deletes only expired metric data according to retention settings.

## Realtime

Successful new metric buckets publish:

```text
metric.updated
```

The message is organization-scoped and contains only safe aggregate fields. Duplicate retries do not publish a second message. REST APIs remain authoritative after reconnect.

## Edge CLI

The Edge Agent supports simulated aggregate metrics:

```text
visionguard-edge simulate-metrics
visionguard-edge metrics-queue
visionguard-edge flush-metrics
```

Simulation uses safe cached camera configuration, produces deterministic 60-second buckets when seed/start/count options are supplied, and never claims values came from AI.

## Configuration

- `METRICS_MAX_BATCH_SIZE`
- `METRICS_ALLOWED_BUCKET_SECONDS`
- `METRICS_MAX_FUTURE_SKEW_SECONDS`
- `METRICS_MAX_INGESTION_AGE_DAYS`
- `METRICS_RAW_RETENTION_DAYS`
- `METRICS_DAILY_RETENTION_DAYS`
- `METRICS_CURRENT_STALE_SECONDS`
- `METRICS_MAX_QUERY_DAYS`
- `METRICS_MAX_TIMESERIES_POINTS`
- `METRICS_WORKER_POLL_SECONDS`
- `EDGE_AGENT_METRICS_OUTBOX_PATH`

## Current Limitations

Task 7 contains no RTSP ingestion, AI detection, tracking, frontend pages, charts, event generation, notifications, WhatsApp/SMS/push, billing, or production deployment. Future real metrics will come after Edge RTSP ingestion, person detection, tracking, and rule evaluation.
