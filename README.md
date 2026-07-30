# VisionGuard AI

VisionGuard AI is a modular-monolith school safety platform with a Next.js web frontend, a FastAPI backend, and a separate Python Edge Agent. The repository currently includes the foundation, staff authentication and organization management, secure Edge device pairing and heartbeat, camera registration, normalized zones, Edge configuration sync, camera-health monitoring, a simulated event/media pipeline, Redis-backed real-time event delivery, alert rules, durable in-app notifications, queued transactional email delivery, and anonymous campus metrics for occupancy, entries, and exits. The Edge Agent also contains local RTSP, detector-provider, tracking, and counting foundations under validation. Their presence does not establish a configured model, accepted camera runtime, detector accuracy, or production readiness.

## Architecture Summary

- `frontend/`: Next.js App Router application with public login/signup, invitation acceptance, protected operations routes, backend-cookie session integration, CSRF-aware API calls, and authenticated WebSocket resync.
- `backend/`: FastAPI service with health/readiness, owner registration, staff auth, Edge pairing, camera metadata, normalized zone, Edge config, camera-health, simulated event ingestion, media upload coordination, incident review APIs, alert-rule APIs, notification APIs, anonymous metrics APIs, Resend webhook handling, and authenticated event/notification/metric WebSockets.
- `edge-agent/`: separate Python package for secure device pairing, encrypted local camera credentials, Edge-only RTSP stream-health ingestion, authenticated heartbeats, safe configuration sync, simulated event submission, simulated aggregate metrics, durable offline queue retry, and local detector/provider foundations. The current runtime still requires an approved checksum-verified local model and environment-specific acceptance.
- `infrastructure/`: deployment and infrastructure notes for the current phase.
- `docker-compose.yml`: local development stack for PostgreSQL, Redis, MinIO, backend, and frontend.

## Prerequisites

- Node.js 20 or newer
- npm 10 or newer
- `uv` for Python dependency management
- Python 3.12 for the target backend and edge-agent runtime
- Docker Desktop with Docker Compose for full containerized local validation

## Environment Setup

Create a local `.env` file from `.env.example` and adjust values only for your machine or local network. The defaults are safe for development and must not be used in production.

## Local Setup

Containerized workflow:

```bash
cp .env.example .env
make dev
```

Native workflow:

```bash
cp .env.example .env
make setup
```

## Docker Commands

- `make dev`: start the local stack with rebuilds
- `make stop`: stop containers
- `make restart`: rebuild and restart containers
- `make logs`: stream Docker Compose logs
- `make build`: build container images
- `make clean`: remove containers, volumes, and orphans

## Native Development Commands

- `uv run --directory backend uvicorn app.main:app --reload`
- `uv run --directory backend visionguard-db seed`
- `uv run --directory backend visionguard-db reset --force`
- `uv run --directory backend visionguard-notification-worker`
- `uv run --directory backend visionguard-metrics-worker --once`
- `cd frontend && npm run dev`
- `uv run --directory edge-agent visionguard-edge health`
- `uv run --directory edge-agent visionguard-edge pair --name "Main Security Server"`
- `uv run --directory edge-agent visionguard-edge heartbeat --once`
- `uv run --directory edge-agent visionguard-edge sync-config`
- `uv run --directory edge-agent visionguard-edge cameras`
- `uv run --directory edge-agent visionguard-edge camera-credentials list`
- `uv run --directory edge-agent visionguard-edge camera-test --camera-id <camera-id>`
- `uv run --directory edge-agent visionguard-edge streams`
- `uv run --directory edge-agent visionguard-edge doctor`
- `uv run --directory edge-agent visionguard-edge local-analyzer`
- `uv run --directory edge-agent visionguard-edge simulate-event --event-type intrusion`
- `uv run --directory edge-agent visionguard-edge event-queue`
- `uv run --directory edge-agent visionguard-edge flush-events`
- `uv run --directory edge-agent visionguard-edge simulate-metrics`
- `uv run --directory edge-agent visionguard-edge metrics-queue`
- `uv run --directory edge-agent visionguard-edge flush-metrics`
- `uv run --directory edge-agent visionguard-edge run`

## Testing Commands

- `make test`
- `make lint`
- `make format`
- `make typecheck`
- `cd frontend && npm run build`
- `uv run --directory backend alembic upgrade head`

## Service URLs

- Frontend: `http://localhost:3000`
- Backend API: `http://localhost:8000`
- Backend health: `http://localhost:8000/health`
- Backend versioned health: `http://localhost:8000/api/v1/health`
- Backend readiness: `http://localhost:8000/api/v1/readiness`
- Backend current session: `http://localhost:8000/api/v1/auth/me`
- Backend event WebSocket: `ws://localhost:8000/api/v1/ws/events`
- Backend alert rules: `http://localhost:8000/api/v1/alert-rules`
- Backend notifications: `http://localhost:8000/api/v1/notifications`
- Backend notification deliveries: `http://localhost:8000/api/v1/notification-deliveries`
- Backend metrics current: `http://localhost:8000/api/v1/metrics/current`
- Backend metrics summary: `http://localhost:8000/api/v1/metrics/summary`
- Backend Resend webhook: `http://localhost:8000/api/v1/webhooks/resend`
- Edge pairing: `http://localhost:8000/api/v1/edge/pair`
- MinIO API: `http://localhost:9000`
- MinIO Console: `http://localhost:9001`
- Frontend dashboard: `http://localhost:3000/dashboard`
- Frontend events: `http://localhost:3000/events`
- Frontend cameras: `http://localhost:3000/cameras`
- Frontend Edge devices: `http://localhost:3000/edge-devices`
- Frontend staff: `http://localhost:3000/staff`
- Frontend alert rules: `http://localhost:3000/alert-rules`
- Frontend notifications: `http://localhost:3000/notifications`
- Frontend metrics: `http://localhost:3000/metrics`

## Troubleshooting

- If `make setup` fails, ensure `uv`, `node`, and `npm` are installed and on `PATH`.
- If backend or edge-agent commands fail locally, verify you are using Python 3.12 for full runtime compatibility.
- If Docker commands fail, install Docker Desktop and confirm `docker compose` is available.
- If browser API calls fail, check `NEXT_PUBLIC_API_BASE_URL` in `.env`.
- If protected pages fail inside Docker, check the server-only `BACKEND_INTERNAL_API_BASE_URL` value.
- The database seed command prints a development-only owner password if `BACKEND_SEED_OWNER_PASSWORD` is unset.
- Authentication uses `BACKEND_AUTH_SECRET_KEY`; change the development value before sharing an environment with anyone else.
- Edge Agent pairing, credential storage, rotation, revocation, and heartbeat operations are documented in [`docs/EDGE_PAIRING.md`](docs/EDGE_PAIRING.md).
- Camera registration, normalized zones, Edge configuration sync, and camera-health reporting are documented in [`docs/CAMERA_MANAGEMENT.md`](docs/CAMERA_MANAGEMENT.md).
- Simulated event ingestion, media upload, incident review, and Edge offline queue behavior are documented in [`docs/EVENT_PIPELINE.md`](docs/EVENT_PIPELINE.md).
- Authenticated Redis-backed real-time event delivery is documented in [`docs/REALTIME_EVENTS.md`](docs/REALTIME_EVENTS.md).
- Alert rules, durable notification evaluation, in-app notifications, email delivery, cooldown, and Resend webhook behavior are documented in [`docs/ALERTS_NOTIFICATIONS.md`](docs/ALERTS_NOTIFICATIONS.md).
- Anonymous occupancy, entry, and exit metrics are documented in [`docs/CAMPUS_METRICS.md`](docs/CAMPUS_METRICS.md).
- Frontend/backend integration is documented in [`docs/FRONTEND_INTEGRATION.md`](docs/FRONTEND_INTEGRATION.md).
- Secure Edge-only RTSP ingestion and local camera credentials are documented in [`docs/EDGE_RTSP.md`](docs/EDGE_RTSP.md).
- The pairing-free loopback video analyzer used by `/demo` is documented in [`docs/LOCAL_VIDEO_ANALYZER.md`](docs/LOCAL_VIDEO_ANALYZER.md).
