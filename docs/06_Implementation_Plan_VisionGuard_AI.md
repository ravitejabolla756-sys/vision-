# VisionGuard AI - Implementation Plan & Development Roadmap

> [!IMPORTANT]
> **Vision OS V2 transition notice (29 July 2026):** This June 2026 document is
> historical planning material, not a current capability, price, accuracy, provider,
> compliance or launch commitment. Current authority is `MVP_SCOPE.md`,
> `ARCHITECTURE_V1.md`, `API_CONVENTIONS.md`, `SECURITY_RULES.md`,
> `IMPLEMENTATION_CHECKLIST.md`, `ROADMAP.md` and `VISION_OS_V2_CAPABILITY_AUDIT.md`.
> V2 contracts are in `VISION_OS_V2_CONTRACTS.md`. Unsupported features remain planned or absent.
**Version:** 1.0  
**Date:** June 2026  
**Timeline:** Historical estimate; superseded by evidence-gated delivery in `ROADMAP.md`
**Team Size:** 2 full-stack engineers

---

## 1. Phase Overview

```
PHASE 1: MVP (Weeks 1-8)           PHASE 2: Hardening (Weeks 9-10)  PHASE 3: Launch Prep (Weeks 11-12)
├─ Core AI detection               ├─ Performance testing          ├─ Pilot deployment
├─ Real-time streaming             ├─ Security audit               ├─ User onboarding
├─ Alert pipeline                  ├─ Mobile app optimization      ├─ Marketing prep
├─ Dashboard (basic)               └─ Documentation                └─ Go-to-market
└─ Mobile app (iOS/Android)
```

---

## 2. Detailed Sprint Breakdown (12-Week Plan)

### Week 1-2: Foundation & Setup

**Goal:** Development environment ready, core infrastructure deployed

#### Week 1 Tasks

| Task | Owner | Duration | Deliverable |
|------|-------|----------|-------------|
| **Backend Setup** | Engineer A | 3 days | FastAPI boilerplate, Docker setup |
| AWS account provisioning | Engineer A | 1 day | VPC, RDS, S3 buckets ready |
| PostgreSQL schema design | Engineer A | 2 days | All core tables created (see TRD) |
| **Frontend Setup** | Engineer B | 3 days | Next.js + Tailwind boilerplate |
| Git + CI/CD setup | Engineer B | 1 day | GitHub Actions workflow |
| Design system (Figma) | Engineer B | 1 day | Component library started |
| **Edge AI Setup** | Engineer A | 2 days | Docker container, YOLOv11 model |

**Checklist:**
- ✓ Developers can run `docker-compose up` and see FastAPI on localhost:8000
- ✓ Frontend runs on localhost:3000 with hot reload
- ✓ PostgreSQL accessible, migrations working
- ✓ S3 bucket for snapshots ready
- ✓ GitHub Actions pipeline passes lint tests

#### Week 2 Tasks

| Task | Owner | Duration | Deliverable |
|------|-------|----------|-------------|
| **Auth System** | Engineer A | 3 days | JWT + password hashing + 2FA scaffold |
| User registration API | Engineer A | 2 days | POST /auth/register with validation |
| Email verification (SendGrid) | Engineer A | 1 day | Email sent, verified schema |
| **Dashboard Layout** | Engineer B | 2 days | Navigation structure, grid layout |
| Login screen (UI) | Engineer B | 1 day | Form validation, error states |
| Live camera placeholder | Engineer B | 2 days | HLS.js integration, test stream |
| **Edge AI** | Engineer A | 2 days | RTSP stream ingestion, person detection working locally |

**Checklist:**
- ✓ User can sign up with email, receives verification email
- ✓ Login works, JWT issued, stored in cookies
- ✓ Dashboard loads (no data yet, just layout)
- ✓ Edge AI can detect persons on test RTSP stream

---

### Week 3-4: Core Detection Pipeline

**Goal:** End-to-end event detection → cloud → database working

#### Week 3 Tasks

| Task | Owner | Duration | Deliverable |
|------|-------|----------|-------------|
| **Event Detection (Edge)** | Engineer A | 4 days | Person + crowd + fall detection logic |
| ByteTrack integration | Engineer A | 1 day | Track persons across frames |
| Snapshot capture on event | Engineer A | 1 day | Save snapshot to local /data |
| **Event Upload** | Engineer A | 2 days | Edge → Cloud HTTPS tunnel + retry logic |
| Event API endpoint | Engineer A | 1 day | POST /api/events (cloud receives) |
| Event DB storage | Engineer A | 1 day | INSERT into events table, validated |
| **Notification Skeleton** | Engineer A | 1 day | Notification service architecture |

**Checklist:**
- ✓ Edge detects fight in test video, saves snapshot
- ✓ Event uploaded to cloud within 2 seconds
- ✓ Event visible in PostgreSQL
- ✓ Notification service enqueues but doesn't send yet

#### Week 4 Tasks

| Task | Owner | Duration | Deliverable |
|------|-------|----------|-------------|
| **Notification Channels** | Engineer A | 3 days | Twilio (WhatsApp), SendGrid (Email), FCM (Push) |
| Alert rule engine | Engineer A | 2 days | Query alert rules, decide who to notify |
| WhatsApp alerts working | Engineer A | 1 day | Test: Receive fight alert on phone |
| **Dashboard Events** | Engineer B | 3 days | Event timeline, card display, filtering |
| Event detail modal | Engineer B | 2 days | Show snapshot, metadata, dismiss button |
| WebSocket integration | Engineer B | 1 day | Real-time event arrival (no data yet) |
| **Mobile App** | Engineer B | 2 days | Flutter project, login screen, auth flow |

**Checklist:**
- ✓ WhatsApp message arrives with fight detection within 2 sec
- ✓ Email sent 5 seconds after event
- ✓ Dashboard shows event in timeline
- ✓ Mobile app: Login screen works, can authenticate
- ✓ Mobile WebSocket connected (will display events in Week 5)

---

### Week 5-6: Dashboard & Mobile Core

**Goal:** Full dashboard and mobile app basic functionality

#### Week 5 Tasks

| Task | Owner | Duration | Deliverable |
|------|-------|----------|-------------|
| **Dashboard** | Engineer B | 4 days | Live feeds grid, events timeline, real-time |
| Video playback (30-sec clips) | Engineer B | 1 day | S3 video files, HLS.js scrubber |
| Analytics page (basic) | Engineer B | 1 day | Event count chart, breakdown by type |
| Settings page | Engineer B | 1 day | Organization settings (no camera add yet) |
| **Mobile App** | Engineer B | 3 days | Home screen, alerts tab, live camera view |
| Push notifications (mobile) | Engineer B | 1 day | Firebase Cloud Messaging integration |
| Camera list + switching | Engineer B | 1 day | Swipe between cameras on mobile |

**Checklist:**
- ✓ Dashboard: Live feeds update, new events appear instantly
- ✓ Click event → see 30-sec video of fight/fall
- ✓ Mobile app: Tap alert → see video on phone
- ✓ Both web & mobile receive real-time updates via WebSocket

#### Week 6 Tasks

| Task | Owner | Duration | Deliverable |
|------|-------|----------|-------------|
| **Fire & Smoke Detection** | Engineer A | 3 days | Custom YOLO model training or pre-trained model |
| Intrusion (zone crossing) | Engineer A | 1 day | PostGIS zone queries, person entering check |
| **Onboarding Wizard** | Engineer B | 2 days | Camera discovery, credential entry, setup steps |
| Camera health status | Engineer B | 1 day | Dashboard shows camera online/offline |
| Alert configuration UI | Engineer B | 2 days | Modal to create/edit alert rules |
| **Mobile App** | Engineer B | 2 days | Event detail, dismiss with feedback, full replay |

**Checklist:**
- ✓ Can detect fire in test video (confidence >70%)
- ✓ Onboarding wizard guides user through setup
- ✓ School admin can create custom alert rules via UI
- ✓ Mobile: Can watch full video clip, rewind/fast-forward
- ✓ 2 engineers can run a full end-to-end demo

---

### Week 7-8: Polish & Edge Deployment

**Historical goal (not achieved evidence):** production and pilot acceptance now require the gates in `IMPLEMENTATION_CHECKLIST.md`

#### Week 7 Tasks

| Task | Owner | Duration | Deliverable |
|------|-------|----------|-------------|
| **Edge Server** | Engineer A | 3 days | Docker Compose for easy school deployment |
| Auto-scaling detection | Engineer A | 1 day | Handle 8+ cameras efficiently |
| Local event caching | Engineer A | 1 day | Graceful offline operation (no cloud → buffer events) |
| Encryption (credentials) | Engineer A | 1 day | RTSP password hashed, decrypted only in memory |
| **Dashboard Polish** | Engineer B | 2 days | Fix UI bugs, responsive design, mobile layout |
| Heatmap visualization | Engineer B | 1 day | Visual overlay of event hotspots |
| Search/filter events | Engineer B | 1 day | Filter by type, camera, date range |
| **Mobile Optimization** | Engineer B | 1 day | App performance, low-bandwidth mode |

**Checklist:**
- ✓ School IT can `docker-compose up` on their edge PC → everything works
- ✓ Edge server handles network outage, retries when restored
- ✓ Dashboard responsive on tablet
- ✓ Mobile app uses <5MB data on cellular for live feed

#### Week 8 Tasks

| Task | Owner | Duration | Deliverable |
|------|-------|----------|-------------|
| **End-to-End Testing** | Both | 2 days | Simulated fight in lab, verify WhatsApp alert arrives |
| Integration tests | Engineer A | 1 day | API, edge-to-cloud, database |
| Mobile app testing | Engineer B | 1 day | iOS/Android on real devices |
| **Documentation** | Engineer A | 1 day | Deployment guide for schools, API docs |
| **Pilot Deployment** | Engineer B | 1 day | Deploy to 1-2 test schools (friends/family) |

**Checklist:**
- ✓ Walk through complete user journey: signup → alert → dismiss → check analytics
- ✓ Deployment guide: School admin reads & succeeds without questions
- ✓ Mobile app installs on real iPhone and Android
- ✓ Pilot school receives real alerts and uses dashboard

---

### Week 9-10: Hardening & Optimization

**Goal:** Production-grade reliability, security, performance

#### Week 9 Tasks

| Task | Owner | Duration | Deliverable |
|------|-------|----------|-------------|
| **Performance Testing** | Engineer A | 2 days | Load test: 100 concurrent dashboard users, 1000 events/min |
| Database optimization | Engineer A | 1 day | Index tuning, query profiling (pg_stat_statements) |
| API response time <200ms | Engineer A | 1 day | Caching (Redis), optimize queries |
| **Security Audit** | Engineer A | 2 days | Penetration testing basics, OWASP top 10 check |
| RTSP credential handling | Engineer A | 1 day | Ensure no plaintext logs, encrypted storage |
| Rate limiting | Engineer A | 1 day | Prevent brute force, DDoS protection |

**Checklist:**
- ✓ API handles 100 req/sec sustained <200ms avg
- ✓ Dashboard doesn't crash with 100 concurrent users
- ✓ No SQL injection vulnerabilities (tested with SQLmap)
- ✓ RTSP credentials never in logs or cloud storage

#### Week 10 Tasks

| Task | Owner | Duration | Deliverable |
|------|-------|----------|-------------|
| **Mobile Optimization** | Engineer B | 1 day | Binary size <50MB, startup <3 sec |
| Offline-first mobile | Engineer B | 1 day | Mobile works without internet (limited) |
| iOS build & signing | Engineer B | 1 day | App store ready (not published yet) |
| Android build | Engineer B | 1 day | APK ready for manual testing |
| **Documentation** | Both | 2 days | API docs (OpenAPI/Swagger), deployment guide |

**Checklist:**
- ✓ Mobile app App Store build process validated
- ✓ Mobile app <5sec to launch on real hardware
- ✓ Swagger docs at /api/docs (auto-generated from FastAPI)
- ✓ Deployment guide tested with 3rd-party users

---

### Week 11: Go-to-Market Prep

**Goal:** Ready for public launch to paying customers

| Task | Owner | Duration | Deliverable |
|------|-------|----------|-------------|
| Marketing website | Engineer B | 2 days | Landing page, pricing, feature list |
| Video demo | Engineer B | 1 day | 60-sec demo of alert detection → dashboard |
| Sales deck | Engineer A | 1 day | 10-slide pitch for school principals |
| **Final Bug Fixes** | Both | 2 days | Address pilot school feedback |
| **Ops Setup** | Engineer A | 2 days | Monitoring (Prometheus), alerting (PagerDuty) |

**Checklist:**
- ✓ Website live at visionguard.ai
- ✓ Pricing page shows ₹999, ₹1999, ₹3499
- ✓ Demo video embedded on homepage
- ✓ Production monitoring dashboard setup

---

### Week 12: Launch!

| Task | Owner | Duration | Deliverable |
|------|-------|----------|-------------|
| **Soft Launch** | Both | 1 day | Beta sign-ups open, apply to 10 pilot schools |
| **Support Setup** | Engineer B | 1 day | Intercom chat on website, email support |
| **Onboarding Calls** | Engineer A | 2 days | Meet 5 pilot schools, help them deploy |
| **Post-Launch** | Both | 2 days | Monitor errors (Sentry), fix critical bugs |

**Checklist:**
- ✓ First 10 schools signed up, cameras online
- ✓ Zero P1 bugs in production
- ✓ Customer support responding <2 hours
- ✓ Monitoring dashboard shows system health

---

## 3. Development Workflow

### Code Organization

```
visionguard-ai/
├── backend/
│   ├── app/
│   │   ├── main.py                  # FastAPI app entry
│   │   ├── config.py                # Environment vars
│   │   ├── api/
│   │   │   ├── auth.py              # /auth endpoints
│   │   │   ├── events.py            # /events endpoints
│   │   │   ├── alerts.py            # /alerts endpoints
│   │   │   └── cameras.py           # /cameras endpoints
│   │   ├── services/
│   │   │   ├── event_processor.py   # Event detection logic
│   │   │   ├── notification_service.py  # Send alerts
│   │   │   └── auth_service.py      # JWT, passwords
│   │   ├── models/
│   │   │   └── database.py          # SQLAlchemy ORM
│   │   └── utils/
│   │       ├── security.py          # Encryption
│   │       └── helpers.py
│   ├── tests/
│   │   ├── test_auth.py
│   │   ├── test_events.py
│   │   └── conftest.py              # Pytest fixtures
│   ├── migrations/
│   │   └── versions/                # Alembic migrations
│   ├── requirements.txt
│   └── Dockerfile
│
├── frontend/
│   ├── app/
│   │   ├── layout.tsx               # Root layout
│   │   ├── dashboard/
│   │   │   ├── page.tsx
│   │   │   └── layout.tsx
│   │   ├── alerts/
│   │   └── analytics/
│   ├── components/
│   │   ├── EventCard.tsx
│   │   ├── LiveFeed.tsx
│   │   └── AlertModal.tsx
│   ├── lib/
│   │   ├── api.ts                   # Fetch wrapper
│   │   ├── websocket.ts             # Real-time updates
│   │   └── auth.ts
│   ├── __tests__/
│   └── package.json
│
├── mobile/
│   ├── lib/
│   │   ├── main.dart
│   │   ├── screens/
│   │   │   ├── login_screen.dart
│   │   │   └── home_screen.dart
│   │   ├── widgets/
│   │   └── services/
│   │       ├── api_service.dart
│   │       └── auth_service.dart
│   ├── test/
│   └── pubspec.yaml
│
├── edge-ai/
│   ├── app/
│   │   ├── main.py                  # Edge server entry
│   │   ├── detection/
│   │   │   ├── yolo_detector.py
│   │   │   ├── tracker.py           # ByteTrack
│   │   │   └── pose_estimator.py
│   │   ├── streaming/
│   │   │   └── rtsp_client.py
│   │   └── event_engine/
│   │       └── processor.py
│   ├── models/
│   │   ├── yolo11s.pt              # Downloaded on first run
│   │   └── fire_detection.pt
│   ├── Dockerfile
│   └── requirements.txt
│
└── infrastructure/
    ├── terraform/
    │   ├── main.tf
    │   ├── rds.tf
    │   ├── s3.tf
    │   └── variables.tf
    └── docker-compose.yml          # Local dev environment
```

### Git Workflow

```bash
# Create feature branch
git checkout -b feature/fight-detection

# Commit regularly
git add .
git commit -m "feat: Add fight detection with ByteTrack"

# Push & create PR
git push origin feature/fight-detection

# PR checks run automatically:
# - pytest (backend)
# - jest (frontend)
# - ESLint
# - GitHub Actions approval

# Merge after review
# Main branch auto-deploys to staging
```

### Testing Strategy

```
Week 1-2:
- Unit tests only (auth, utils)
- Aim: 60% coverage

Week 3-4:
- API tests (FastAPI TestClient)
- Integration tests (DB, S3)
- Aim: 75% coverage

Week 5-6:
- End-to-end tests (login → event → alert)
- Mobile tests (Flutter test)
- Aim: 80% coverage

Week 7-8:
- Stress tests (1000 events/min)
- Load tests (100 concurrent users)
- Aim: 85% coverage, <200ms API response

Week 9-10:
- Security tests (OWASP, SQL injection)
- Performance tests (database queries)
```

---

## 4. Dependency Timeline

### Critical Path

```
Week 1-2  Foundation
  ↓
Week 3-4  Event Pipeline (Person detection → Cloud → DB)
  ↓
Week 5-6  Dashboard Display + Mobile (Show events to users)
  ↓
Week 7-8  Polish + Deploy (Ship to schools)
  ↓
Week 9-10 Harden (Make production-grade)
  ↓
Week 11   GTM (Market)
  ↓
Week 12   Launch
```

### Parallel Workstreams

**Engineer A (Backend + Edge AI):**
- Auth system (Week 1-2)
- Event detection pipeline (Week 3-4)
- Notification channels (Week 4)
- Edge server deployment (Week 7-8)
- Production monitoring (Week 11)

**Engineer B (Frontend + Mobile):**
- Dashboard layout (Week 2)
- Event display (Week 4)
- Mobile app (Week 5-6)
- Onboarding wizard (Week 6)
- Marketing website (Week 11)

### Blockers & Mitigations

| Blocker | Impact | Mitigation |
|---------|--------|-----------|
| RTSP camera creds not working | Edge AI can't detect | Use mock RTSP stream for testing |
| GPU shortage (RTX 2060) | Can't test detection fast | Use CPU mode (slower but works) |
| School closes for summer | Can't deploy to first customer | Use internal test school or office |
| S3 file uploads slow | Latency spike in demo | Cache snapshots locally, async upload |

---

## 5. Success Criteria

### Week 4 Checkpoint
```
✓ End-to-end event detection (fight) → WhatsApp alert works
✓ 2 team members can run full demo independently
✓ Mobile app login screen works
✓ No critical bugs blocking next sprint
```

### Week 8 Checkpoint (MVP Complete)
```
✓ All 7 core features working (person, fight, fire, fall, intrusion, crowd, alerts)
✓ Dashboard + mobile app fully functional
✓ 1st school successfully deployed, receiving real alerts
✓ Deployment takes school IT <30 min with guide
✓ <5% false alert rate on test video
```

### Week 12 Checkpoint (Launch)
```
✓ 10 schools signed up, paying customers
✓ 99.5% API uptime (7-day measured)
✓ <2 sec event detection latency (edge to alert)
✓ <5% support tickets due to bugs (mostly how-to)
✓ NPS >50 from pilot schools
```

---

## 6. Resource Allocation

### Two-Person Team (16 hrs/day combined)

```
Week 1-2:   Both full-time setup
Week 3-4:   Backend 60% | Frontend 40% (backend carries load)
Week 5-6:   Backend 40% | Frontend 60% (frontend catches up)
Week 7-8:   Both equally (polish sprint)
Week 9-10:  Backend 70% | Frontend 30% (perf/security focus)
Week 11-12: Split by domain (ops/sales)
```

### External Help (Recommended)
- **Week 6:** Hire contractor for fire/smoke model training (1 week, ₹50k)
- **Week 11:** Marketing/sales support (freelancer, not core dev)

---

## 7. Deployment Checklist

### Pre-Production Validation

```
□ All tests passing (100% coverage critical paths)
□ API response times <200ms p99
□ Database queries optimized (EXPLAIN ANALYZE)
□ Security audit passed (no high-risk vulns)
□ RTSP credential handling secure
□ Logging doesn't expose sensitive data
□ Error handling graceful (no 500s on user actions)
□ Monitoring & alerting deployed
□ Runbook documented (how to fix common issues)
```

### Go-Live Preparation

```
□ School IT validated edge server deployment (3 test runs)
□ Support workflow ready (Intercom, email queue)
□ On-call engineer on standby week 1
□ Customer success playbook (onboarding checklist)
□ Monthly billing automated (Razorpay integration)
```

---

## 8. Post-Launch Support Plan

### Week 1-4 Post-Launch
- **Daily standups:** 15 min team sync
- **Support SLA:** <2 hour response, <24 hour resolution
- **Bug hotline:** Engineer available 9am-6pm IST
- **Metrics:** Monitor Sentry for errors, Prometheus for latency

### Week 5+ Post-Launch
- **Weekly releases:** Small bug fixes Friday afternoon
- **Monthly features:** Major features in sprint cycles
- **Customer feedback:** Monthly calls with 3-5 customers

---

## Appendix: Tools & Services

### Development
```
Version Control:      GitHub
CI/CD:                GitHub Actions
Monitoring:           Prometheus + Grafana
Logging:              ELK Stack (Elastic, Logstash, Kibana)
Error Tracking:       Sentry
```

### Cloud Infrastructure
```
Compute:              AWS EC2 (t3.medium)
Database:             AWS RDS PostgreSQL
Storage:              AWS S3
CDN:                  CloudFront
```

### Third-Party APIs
```
Authentication:       AWS Cognito (optional, for Phase 2)
Notifications:        Twilio (WhatsApp/SMS)
Email:                SendGrid
Push:                 Firebase Cloud Messaging
Payment:              Razorpay (India)
```

### Testing & QA
```
API Testing:          Postman / Thunder Client
Load Testing:         k6
Mobile Testing:       BrowserStack (device cloud)
Accessibility:        WAVE, Axe DevTools
```

---

**Document Owner:** Engineering Leadership  
**Last Updated:** June 2026  
**Next Review:** Weekly sprint retrospectives
