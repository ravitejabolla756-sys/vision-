# VisionGuard AI - Technical Requirements Document (TRD)

> [!IMPORTANT]
> **Vision OS V2 transition notice (29 July 2026):** This June 2026 document is
> historical planning material, not a current capability, price, accuracy, provider,
> compliance or launch commitment. Current authority is `MVP_SCOPE.md`,
> `ARCHITECTURE_V1.md`, `API_CONVENTIONS.md`, `SECURITY_RULES.md`,
> `IMPLEMENTATION_CHECKLIST.md`, `ROADMAP.md` and `VISION_OS_V2_CAPABILITY_AUDIT.md`.
> V2 contracts are in `VISION_OS_V2_CONTRACTS.md`. Unsupported features remain planned or absent.
**Version:** 1.0  
**Date:** June 2026  
**Status:** Historical / Superseded
**Audience:** Engineering, DevOps, QA

---

## 1. Architecture Overview

VisionGuard uses a hybrid edge-cloud architecture to minimize bandwidth, maximize responsiveness, and ensure reliability during internet outages.

```
┌─────────────────────────────────────────────────────────────────┐
│                        SCHOOL PREMISES                          │
├─────────────────────────────────────────────────────────────────┤
│                                                                  │
│  IP Cameras 1-8 ──┐                                             │
│  (RTSP stream)    │                                             │
│                   ├──→ [ Edge AI Server ]                       │
│  Cameras 9-16 ────┤    (Docker container)                      │
│                   │    - YOLO11 detection                      │
│  Cameras 17-24 ───┤    - Event engine                          │
│                   │    - Redis cache                           │
│  (WiFi/PoE)       │    - PostgreSQL (local)                    │
│                   └───→ [ Local Storage ]                       │
│                        (SSD 500GB min)                         │
│                                                                  │
└─────────────────────────────────────────────────────────────────┘
                              ↓
                    (Secure HTTPS Tunnel)
                              ↓
┌─────────────────────────────────────────────────────────────────┐
│                       CLOUD INFRASTRUCTURE                      │
├─────────────────────────────────────────────────────────────────┤
│                                                                  │
│  ┌───────────────────┐      ┌──────────────┐                   │
│  │  API Gateway      │      │  WebSocket   │                   │
│  │  (FastAPI)        │  ←→  │  Server      │                   │
│  │  Load balanced    │      │  (real-time) │                   │
│  └───────────────────┘      └──────────────┘                   │
│           ↓                                                     │
│  ┌─────────────────────────────────────────┐                   │
│  │  Microservices                          │                   │
│  │  - Auth service                         │                   │
│  │  - Event aggregation service            │                   │
│  │  - Notification service                 │                   │
│  │  - Analytics service                    │                   │
│  └─────────────────────────────────────────┘                   │
│           ↓                                                     │
│  ┌─────────────────────────────────────────┐                   │
│  │  Data Layer                             │                   │
│  │  - PostgreSQL (primary)                 │                   │
│  │  - Redis (cache, sessions)              │                   │
│  │  - S3 (event snapshots, videos)         │                   │
│  └─────────────────────────────────────────┘                   │
│           ↓                                                     │
│  ┌─────────────────────────────────────────┐                   │
│  │  External Services                      │                   │
│  │  - WhatsApp API (Twilio)                │                   │
│  │  - SMS (AWS SNS)                        │                   │
│  │  - Email (SendGrid)                     │                   │
│  │  - Push notifications (FCM)             │                   │
│  └─────────────────────────────────────────┘                   │
│                                                                  │
└─────────────────────────────────────────────────────────────────┘
```

---

## 2. Edge AI Server Specification

### Hardware Requirements (Minimum)

| Component | Spec | Rationale |
|-----------|------|-----------|
| **CPU** | Intel i5-10th gen or Ryzen 5 (6 cores) | Process 8 RTSP streams at 24fps |
| **RAM** | 16 GB | Cache video frames, maintain YOLO models |
| **GPU** | NVIDIA RTX 2060 or equivalent | Real-time YOLO inference |
| **Storage** | 500GB SSD | Local event cache, model weights |
| **Network** | Gigabit Ethernet | Stable camera ingest |
| **Power** | UPS (30 min backup) | Graceful shutdown during outage |
| **OS** | Ubuntu 22.04 LTS | Container runtime, stability |

### Deployment Model
- **Form factor:** Desktop/small form-factor PC in server room or network closet
- **Setup time:** <15 minutes (auto-camera discovery, one-click deployment)
- **Maintenance:** Automated updates via Docker pull, zero-downtime restarts

### Configuration
```yaml
Edge AI Server Config:
  camera_settings:
    max_streams: 8
    resolution: 1280x720 (per camera)
    fps: 24
    codec: H.264 (RTSP standard)
  
  detection_models:
    person: YOLOv11s
    fire_smoke: Custom YOLOv11 (trained on fire data)
    fall: Pose estimation (PoseNet) + temporal analysis
  
  inference:
    batch_size: 4
    confidence_threshold: 0.5 (tunable per event)
    nms_threshold: 0.45
  
  storage:
    local_cache: 500GB (7-day rolling buffer)
    snapshot_retention: 30 days
    event_log_retention: 90 days
  
  network:
    outbound_bandwidth: 2-5 Mbps (event uploads only)
    local_ingest: Gigabit Ethernet
    backup_network: LTE modem failover (optional)
```

---

## 3. Cloud Infrastructure

### Deployment Platform
- **Primary:** AWS (India region: ap-south-1 Mumbai)
- **Backup:** Multi-AZ failover within region
- **CDN:** CloudFront for static assets
- **Infrastructure-as-Code:** Terraform

### Compute
- **API servers:** 3x t3.medium instances (auto-scaling 2-10 based on load)
- **Background workers:** 3x t3.small (event processing, cleanup jobs)
- **WebSocket server:** 2x t3.large (real-time notifications)
- **Container orchestration:** Docker Swarm or Kubernetes (ECS)

### Database
- **Primary:** PostgreSQL 15 on RDS (db.t3.large, 500GB storage)
- **Read replicas:** 2x standby for analytics queries
- **Backup:** Automated daily backups, 30-day retention
- **Connection pooling:** PgBouncer (256 pool)

### Caching & Sessions
- **Redis:** 6x ElastiCache (cache.r6g.xlarge), cluster mode enabled
- **Use cases:** 
  - Session storage (15 min TTL)
  - Event deduplication (1 min sliding window)
  - Camera health status (5 min refresh)
  - Rate limiting counters

### Storage
- **S3 buckets:**
  - `visionguard-snapshots/` (1-year retention, Glacier after 90 days)
  - `visionguard-video-clips/` (30-day retention)
  - `visionguard-logs/` (7-year retention for compliance)
- **Object lifecycle:** Auto-archive to Glacier after 90 days, delete after 1 year

### Networking
- **VPC:** Private subnets for RDS, Redis; public for API Gateway
- **WAF:** AWS WAF rules for rate limiting, SQL injection, XSS
- **DDoS:** CloudFlare DDoS protection (paid tier)
- **VPN:** Site-to-site VPN for edge server ↔ cloud (TLS 1.3)

---

## 4. Tech Stack

### Backend
| Component | Technology | Version | Rationale |
|-----------|-----------|---------|-----------|
| API Framework | FastAPI | 0.104+ | Async, fast, built-in OpenAPI docs |
| Language | Python | 3.11+ | ML ecosystem, rapid iteration |
| Web Server | Uvicorn | 0.24+ | ASGI, production-ready |
| Async Task Queue | Celery + Redis | Latest | Async notifications, event processing |
| Database ORM | SQLAlchemy | 2.0+ | Flexible, type-safe |
| Authentication | JWT (PyJWT) | 2.8+ | Stateless, scalable |
| Validation | Pydantic | 2.0+ | Type hints, automatic validation |

### Frontend - Web
| Component | Technology | Version |
|-----------|-----------|---------|
| Framework | Next.js | 14+ |
| UI Library | React | 18+ |
| Styling | Tailwind CSS | 3.3+ |
| State Mgmt | Zustand | 4.4+ |
| Real-time | Socket.io client | 4.5+ |
| Charts | Recharts | 2.7+ |
| Video player | HLS.js | 1.4+ |
| Form handling | React Hook Form | 7.45+ |

### Frontend - Mobile
| Component | Technology |
|-----------|-----------|
| Framework | Flutter | 3.10+ |
| State Mgmt | Riverpod | 2.3+ |
| Video streaming | flutter_vlc_player | |
| Local storage | Hive | |
| Push notifications | Firebase Cloud Messaging | |

### Edge AI
| Component | Technology |
|-----------|-----------|
| Detection | YOLOv11/YOLOv12 |
| Tracking | ByteTrack |
| Pose estimation | YOLOv8 Pose |
| Inference | TensorRT (GPU) / ONNX Runtime (CPU) |
| Container | Docker + Docker Compose |
| Video processing | OpenCV (C++) |

### DevOps & Infrastructure
| Tool | Purpose |
|------|---------|
| Docker | Containerization (edge + cloud) |
| Terraform | IaC for AWS |
| GitHub Actions | CI/CD pipeline |
| Prometheus | Metrics collection |
| ELK Stack | Centralized logging |
| Sentry | Error tracking |

---

## 5. API Design

### Base URL
```
https://api.visionguard.ai/v1
```

### Authentication
```
Authorization: Bearer <JWT_token>
X-Api-Key: <optional for integrations>
```

### Core Endpoints (Schema)

#### 1. Cameras
```
GET    /cameras                    # List all cameras
GET    /cameras/{camera_id}        # Get camera details
POST   /cameras                    # Register new camera
PATCH  /cameras/{camera_id}        # Update camera (zones, alerts)
DELETE /cameras/{camera_id}        # Deregister camera
GET    /cameras/{camera_id}/health # Get camera status
```

#### 2. Events
```
GET    /events                     # List events (paginated)
GET    /events/{event_id}          # Get event details
GET    /events/search?type=fight&date_from=2026-01-01
POST   /events/{event_id}/dismiss  # Dismiss false alert
GET    /events/{event_id}/replay   # Get 30-sec video clip
```

#### 3. Alerts & Notifications
```
GET    /alerts                     # Get alert rules
POST   /alerts                     # Create new alert rule
PATCH  /alerts/{alert_id}          # Update rule
DELETE /alerts/{alert_id}          # Delete rule
POST   /alerts/{alert_id}/test     # Send test alert
```

#### 4. Analytics
```
GET    /analytics/daily?camera_id=1&metric=crowd_count
GET    /analytics/heatmap?camera_id=1
GET    /analytics/peak_hours
POST   /analytics/export?format=csv
```

#### 5. Users & Access
```
POST   /auth/register              # New user
POST   /auth/login                 # Email + password
POST   /auth/refresh               # Refresh JWT
POST   /auth/logout                # Invalidate token
GET    /users/{user_id}            # Get profile
PATCH  /users/{user_id}            # Update profile
POST   /users/{user_id}/2fa        # Enable 2FA
```

#### 6. Organization Settings
```
GET    /org/{org_id}               # Organization details
PATCH  /org/{org_id}               # Update settings
GET    /org/{org_id}/users         # List staff
POST   /org/{org_id}/users         # Invite staff
GET    /org/{org_id}/billing       # Billing info
POST   /org/{org_id}/subscription  # Upgrade plan
```

### Response Format
```json
{
  "success": true,
  "data": {
    "event_id": "evt_123abc",
    "camera_name": "Gate 1",
    "type": "fight",
    "timestamp": "2026-06-30T14:32:45Z",
    "confidence": 0.94,
    "snapshot_url": "https://s3.amazonaws.com/snapshots/evt_123abc.jpg"
  },
  "error": null,
  "meta": {
    "request_id": "req_xyz789",
    "timestamp": "2026-06-30T14:32:46Z"
  }
}
```

### Error Codes
```
200 OK
201 Created
204 No Content
400 Bad Request (invalid params)
401 Unauthorized (missing/invalid JWT)
403 Forbidden (no permission)
404 Not Found
429 Too Many Requests (rate limit)
500 Internal Server Error
503 Service Unavailable
```

---

## 6. Database Schema (PostgreSQL)

### Core Tables

```sql
-- Organizations (schools)
CREATE TABLE organizations (
  id UUID PRIMARY KEY,
  name VARCHAR(255) NOT NULL,
  email VARCHAR(255) UNIQUE NOT NULL,
  phone VARCHAR(20),
  address TEXT,
  city VARCHAR(100),
  state VARCHAR(100),
  plan VARCHAR(50), -- 'starter' | 'professional' | 'enterprise'
  subscription_status VARCHAR(50), -- 'active' | 'suspended' | 'canceled'
  subscription_end_date TIMESTAMP,
  camera_limit INT DEFAULT 4,
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  deleted_at TIMESTAMP -- soft delete
);

-- Cameras
CREATE TABLE cameras (
  id UUID PRIMARY KEY,
  org_id UUID NOT NULL REFERENCES organizations(id),
  name VARCHAR(255) NOT NULL, -- "Gate 1", "Lab 3"
  rtsp_url VARCHAR(500) NOT NULL, -- Encrypted
  location_lat FLOAT,
  location_lng FLOAT,
  status VARCHAR(50), -- 'online' | 'offline' | 'error'
  last_heartbeat TIMESTAMP,
  resolution_width INT DEFAULT 1280,
  resolution_height INT DEFAULT 720,
  fps INT DEFAULT 24,
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Events (detections)
CREATE TABLE events (
  id UUID PRIMARY KEY,
  org_id UUID NOT NULL REFERENCES organizations(id),
  camera_id UUID NOT NULL REFERENCES cameras(id),
  type VARCHAR(50) NOT NULL, -- 'person' | 'fight' | 'fire' | 'fall' | 'intrusion' | 'crowd'
  confidence FLOAT, -- 0.0-1.0
  timestamp TIMESTAMP NOT NULL,
  snapshot_s3_key VARCHAR(500), -- S3 path
  video_clip_s3_key VARCHAR(500), -- 30-sec MP4
  zone_id UUID, -- Which zone triggered? (optional)
  metadata JSONB, -- Detection details (person count, location, etc)
  dismissed_by UUID REFERENCES users(id), -- If staff marked as false alert
  dismissed_at TIMESTAMP,
  alert_sent BOOLEAN DEFAULT false,
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  INDEX (org_id, timestamp DESC),
  INDEX (camera_id, type, timestamp DESC)
);

-- Alert Rules
CREATE TABLE alert_rules (
  id UUID PRIMARY KEY,
  org_id UUID NOT NULL REFERENCES organizations(id),
  name VARCHAR(255), -- "Fight Detection", "Crowding in Hall 2"
  event_type VARCHAR(50) NOT NULL,
  camera_id UUID REFERENCES cameras(id), -- null = all cameras
  condition_threshold INT, -- For crowd: min person count
  enabled BOOLEAN DEFAULT true,
  notify_channels TEXT[] DEFAULT ARRAY['whatsapp'], -- 'whatsapp' | 'sms' | 'email' | 'push'
  notify_users UUID[] DEFAULT ARRAY[]::uuid[], -- User IDs to notify
  suppress_duration_sec INT DEFAULT 60, -- Deduplicate alerts within 60s
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Users
CREATE TABLE users (
  id UUID PRIMARY KEY,
  org_id UUID NOT NULL REFERENCES organizations(id),
  email VARCHAR(255) UNIQUE NOT NULL,
  password_hash VARCHAR(255) NOT NULL,
  phone VARCHAR(20),
  role VARCHAR(50), -- 'admin' | 'operator' | 'viewer'
  first_name VARCHAR(100),
  last_name VARCHAR(100),
  whatsapp_phone VARCHAR(20), -- For WhatsApp alerts
  sms_phone VARCHAR(20),
  push_token VARCHAR(500), -- FCM token for mobile
  mfa_enabled BOOLEAN DEFAULT false,
  mfa_secret VARCHAR(255), -- TOTP secret
  last_login TIMESTAMP,
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  deleted_at TIMESTAMP
);

-- Zones (restricted areas, hallways, etc)
CREATE TABLE zones (
  id UUID PRIMARY KEY,
  camera_id UUID NOT NULL REFERENCES cameras(id),
  name VARCHAR(255), -- "Staff Room", "Lab 2", "Gate Entry"
  zone_type VARCHAR(50), -- 'restricted' | 'parking' | 'corridor' | 'generic'
  polygon GEOMETRY, -- PostGIS: boundary of zone
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Notifications sent
CREATE TABLE notification_logs (
  id UUID PRIMARY KEY,
  org_id UUID NOT NULL,
  event_id UUID NOT NULL REFERENCES events(id),
  user_id UUID REFERENCES users(id),
  channel VARCHAR(50), -- 'whatsapp' | 'sms' | 'email' | 'push'
  recipient VARCHAR(255), -- Phone / email
  status VARCHAR(50), -- 'pending' | 'sent' | 'failed'
  external_id VARCHAR(255), -- Twilio message ID, etc
  sent_at TIMESTAMP,
  read_at TIMESTAMP,
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Audit Log
CREATE TABLE audit_logs (
  id UUID PRIMARY KEY,
  org_id UUID NOT NULL,
  user_id UUID REFERENCES users(id),
  action VARCHAR(255), -- "create_alert_rule", "dismiss_event", etc
  resource_type VARCHAR(100), -- "event", "alert_rule", "camera"
  resource_id VARCHAR(255),
  old_values JSONB,
  new_values JSONB,
  ip_address INET,
  user_agent TEXT,
  timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  INDEX (org_id, timestamp DESC)
);
```

---

## 7. Event Processing Pipeline

```python
# Pseudocode for event detection → alert flow

class EdgeAIServer:
    def process_frame(self, camera_id, frame):
        # 1. Run YOLO detection
        detections = self.yolo_model.predict(frame)
        
        # 2. Track persons across frames (ByteTrack)
        tracked = self.tracker.update(detections)
        
        # 3. Classify actions (fight, fall, etc)
        events = []
        for track in tracked:
            action = self.classify_action(track)
            if action.confidence > 0.7:
                events.append({
                    'type': action.type,
                    'confidence': action.confidence,
                    'zone_id': self.map_zone(track.bbox),
                    'timestamp': datetime.now(),
                    'frame': frame
                })
        
        # 4. Deduplicate (same event within 60s window)
        events = self.deduplicate_events(events)
        
        # 5. Upload to cloud
        for event in events:
            self.upload_to_cloud(event)
            self.cache_locally(event) # Local backup
        
        return events

class CloudEventProcessor:
    async def handle_event(self, event):
        # 1. Store in PostgreSQL
        await db.events.insert(event)
        
        # 2. Query alert rules matching this event
        rules = await db.alert_rules.find(
            org_id=event.org_id,
            event_type=event.type,
            enabled=True
        )
        
        # 3. For each rule, notify users
        for rule in rules:
            # Deduplicate: is this same event already sent in last 60s?
            if await self.is_duplicate(rule.id, event.camera_id):
                continue
            
            await self.send_notifications(rule.notify_users, event, rule)
            await db.notification_logs.insert(notification)
        
        # 4. Cleanup old events (>90 days)
        await self.cleanup_old_events()
```

---

## 8. Scalability & Performance

### Edge AI Server Load
```
8 cameras × 24 fps = 192 fps ingest
YOLO inference: ~100ms per frame (RTX 2060)
= 19.2 frames processed/sec (well within capacity)

Memory: ~2GB per YOLO model × 3 = 6GB ✓ (16GB available)
Storage: 8 cameras × 30 fps × 24h = 20.7 GB/day ✓ (500GB = 24-day buffer)
```

### Cloud API Scalability
```
Estimated traffic:
- 50 schools × 8 cameras × 5 events/day = 2,000 events/day
- Peak: 200 concurrent users (dashboard)

Load testing: t3.medium can handle 500 req/sec sustained
Auto-scaling: 2 min instances → up to 10 based on CPU >70%
```

### Database Performance
```
Event write rate: ~1,000/min peak
Query time: <100ms for 30-day event history (indexed on org_id, timestamp)
Connection pool: 256 (supports 100+ concurrent users)
```

---

## 9. Security & Compliance

### Data Protection
- **In transit:** TLS 1.3, certificate pinning for mobile
- **At rest:** AES-256 for S3 objects, encrypted RDS storage
- **RTSP credentials:** Encrypted vault in edge server, rotated monthly
- **PII:** No facial data stored (Phase 1); later encrypted separately

### Authentication & Authorization
- **JWT:** 15-min access tokens, 7-day refresh tokens (httpOnly cookies)
- **2FA:** TOTP-based (authenticator app), backup codes
- **RBAC:** Principal > VP > Security Officer > Viewer (4 roles)
- **Rate limiting:** 100 req/min per user, 10,000 req/min per IP

### Compliance
- **DPDP Act (India):** Data localization (no EU transfer), consent-based
- **GDPR (future):** Data processing agreement, deletion capability
- **Log retention:** 7-year audit trail, immutable
- **PCI DSS:** Not applicable (no card payments in Phase 1)

### Vulnerability Management
- **Dependency scanning:** GitHub Dependabot, monthly audits
- **SAST:** SonarQube on all pull requests
- **Penetration testing:** Annual third-party assessment
- **Incident response:** <1hr SLA for critical vulnerabilities

---

## 10. Deployment & CI/CD

### Repository Structure
```
visionguard-ai/
├── backend/              # FastAPI
│   ├── app/
│   │   ├── api/          # Endpoints
│   │   ├── services/     # Business logic
│   │   ├── models/       # SQLAlchemy
│   │   ├── schemas/      # Pydantic
│   │   └── utils/
│   ├── tests/
│   ├── Dockerfile
│   └── requirements.txt
├── frontend/             # Next.js
│   ├── app/              # Pages
│   ├── components/
│   ├── lib/
│   └── Dockerfile
├── mobile/               # Flutter
│   ├── lib/
│   └── pubspec.yaml
├── edge-ai/              # Python + Docker
│   ├── detection/        # YOLO models
│   ├── streaming/        # RTSP processing
│   ├── event_engine/     # Event logic
│   └── Dockerfile
├── infrastructure/       # Terraform
│   ├── main.tf
│   ├── rds.tf
│   ├── s3.tf
│   └── networking.tf
└── .github/
    └── workflows/        # GitHub Actions
```

### GitHub Actions Pipeline
```yaml
# On every PR
- Run tests (pytest, jest, flutter test)
- Run linting (flake8, eslint, dartanalyzer)
- Security scan (Dependabot, Snyk)
- Build Docker images
- Deploy to staging

# On merge to main
- Run full test suite
- Deploy to production (blue-green)
- Smoke tests
- Notify ops team
```

### Monitoring & Alerting
```
Metrics to track:
- API response time (p50, p99)
- Event detection latency
- Camera heartbeat (online %)
- Error rate (5xx)
- Queue depth (pending notifications)
- Database connection pool usage

Alerts:
- API error rate > 1% → page on-call
- Camera offline > 5 min → low priority
- Event backlog > 10,000 → warn
- Database CPU > 80% → scale
```

---

## 11. Testing Strategy

### Unit Tests
```
Backend: pytest (target 80% coverage)
Frontend: Jest + React Testing Library
Mobile: Flutter test framework
Edge AI: Mock RTSP streams, test detection accuracy
```

### Integration Tests
```
API ↔ Database: Test all CRUD endpoints
Edge ↔ Cloud: Test event upload, retry logic
Notification pipeline: Mock Twilio, verify messages sent
```

### End-to-End Tests
```
Cypress (web dashboard)
Detox (mobile app)
Simulate real camera feeds (synthetic RTSP)
Verify alerts delivered end-to-end
```

### Performance Tests
```
Load testing: k6 (1,000 concurrent users)
Stress testing: Increase load until failure
Soak testing: 24-hour sustained load
Edge AI: Real-time inference on 8 cameras, measure latency
```

### Security Tests
```
SAST: SonarQube, GitHub CodeQL
DAST: Burp Suite, OWASP ZAP
Dependency audit: Snyk, Dependabot
Penetration testing: Annual third-party
```

---

## 12. Disaster Recovery & Business Continuity

### Recovery Time Objective (RTO)
- **Critical services (alerts):** <1 min
- **Dashboard access:** <5 min
- **API availability:** <15 min

### Recovery Point Objective (RPO)
- **Events:** <1 min (replicated to standby)
- **User data:** <1 hour (automated backups)
- **Camera configs:** <1 hour

### Backup Strategy
```
Database:
- Hourly automated backups (RDS)
- 30-day retention
- Monthly backup to Glacier
- Weekly restore test

Edge AI:
- Camera configs → encrypted S3 (hourly sync)
- Model weights → versioned Docker images
- Local event cache → 7-day rolling buffer

S3 Objects:
- Versioning enabled on all buckets
- Cross-region replication for snapshots
- Lifecycle: Archive after 90 days, delete after 1 year
```

### Failover
```
If primary region unavailable:
1. DNS failover to secondary region (< 1 min)
2. RDS failover to read replica (< 2 min)
3. Edge servers continue running locally (no impact)
4. Notifications buffered and retried when cloud restored
5. Alert schools of degraded service (email + WhatsApp)
```

---

## Appendix A: Configuration Examples

### Edge AI Docker Compose
```yaml
version: '3.8'
services:
  edge-ai:
    image: visionguard/edge-ai:latest
    volumes:
      - ./config.yaml:/app/config.yaml
      - /data/models:/app/models
      - /data/cache:/data/events
    ports:
      - "8000:8000"  # Health check, admin panel
    environment:
      - CLOUD_API_KEY=${CLOUD_API_KEY}
      - CAMERA_URLS=${CAMERA_URLS}
    restart: always
  
  redis:
    image: redis:7-alpine
    ports:
      - "6379:6379"
  
  postgres-local:
    image: postgres:15-alpine
    volumes:
      - /data/postgres:/var/lib/postgresql/data
    environment:
      POSTGRES_PASSWORD: ${DB_PASSWORD}
    restart: always
```

---

**Document Owner:** Engineering Team  
**Next Review:** August 2026  
**Approved By:** [CTO name]
