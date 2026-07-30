# VisionGuard AI - Product Requirements Document (PRD)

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
**Audience:** Product, Engineering, Design

---

## 1. Executive Summary

VisionGuard AI is a B2B SaaS platform that transforms existing CCTV camera infrastructure into an intelligent security and operations assistant. Schools, factories, and other institutions already invest heavily in CCTV systems but only use them for post-incident review. VisionGuard adds real-time AI analysis, converting passive video recording into active threat detection and operational intelligence.

**Problem:** Schools lack real-time visibility into dangerous situations (fights, intrusions, fire) and can only review footage after an incident occurs.

**Solution:** Edge AI processing + cloud dashboard + WhatsApp alerts enable school administrators to detect and respond to threats in seconds instead of hours.

**Target:** Indian schools (Phase 1), then factories, retail, and residential in subsequent phases.

**Commercial model:** Pricing is not approved. Pilot pricing requires measured hardware, storage, notification, support and installation costs.

---

## 2. Problem Statement

### Current State
- Schools operate 20-100+ CCTV cameras across campuses
- Footage is recorded locally or cloud-stored but not actively monitored
- Security incidents (fights, unauthorized entry, fire) are discovered by chance or complaints
- Response time from detection to administrator notification: **hours to days**
- False sense of security from having cameras without having visibility

### Impact
- Violent incidents escalate unchecked
- Intruders access restricted areas undetected
- Fire detection relies on manual observation
- Liability increases when incidents could have been prevented with real-time alerts

---

## 3. Target Market

### Primary: Schools (Phase 1)
- **Segment:** K-12 schools, engineering colleges
- **Geography:** India (tier 1 and 2 cities)
- **Decision Maker:** Principal, Vice Principal, School Security Head
- **Pricing assumption withdrawn:** use a fixed, scoped pilot package until cost of service is measured.
- **Typical Setup:** 12-24 cameras (hallways, gates, parking, labs)

**Why schools first:**
- Single decision maker (principal)
- Emotional urgency around student safety
- Recurring budget (operational expense)
- High word-of-mouth potential
- Reference value for other institutions

### Secondary: Factories & Warehouses (Phase 2)
- **Segment:** Manufacturing, logistics hubs
- **Pricing assumption withdrawn:** use a fixed, scoped pilot package until cost of service is measured.
- **Key Features:** PPE compliance, restricted zone access, vehicle tracking
- **Decision Maker:** Plant manager, Operations head

### Tertiary: Retail, Restaurants, Apartments (Phase 3+)
- Retail: Customer counting, queue analytics, shelf monitoring
- Restaurants: Table occupancy, kitchen hygiene, queue management
- Apartments: Package theft, unauthorized visitors, parking

---

## 4. Core MVP Features (Phase 1: Schools)

### 4.1 Person Detection & Analytics
- **Detect people** in frame with bounding boxes
- **Count people** in specific zones (corridor, playground)
- **Crowd detection** - alert when >X people in zone (e.g., >50 in hallway during class hours)
- **Entry/exit tracking** - detect persons crossing defined boundaries

### 4.2 Intrusion Detection
- **Restricted area entry** - alert when person enters staff room, lab, or server room after hours
- **Boundary crossing** - detect unauthorized entry to parking lot or admin zone
- **Loitering detection** - alert if person lingers in same area >5 minutes (potential threat)

### 4.3 Fire & Smoke Detection
- **Smoke detection** - identify smoke in frame (gray/white billowing patterns)
- **Fire detection** - identify orange/red flames in frame
- **Instant phone alerts** - WhatsApp + SMS + email + push notification (configurable)

### 4.4 Fall Detection
- **Student fall** - detect person falling in classroom/hallway
- **Elderly staff fall** (if applicable)
- **Alert responsible staff member immediately**

### 4.5 Event Engine & Alerts
- **Real-time event logging** - every detection timestamped and stored
- **Configurable thresholds** - suppress false alerts (e.g., 2+ frames before triggering)
- **Notification rules** - which staff get which alerts (principal gets fight alerts, janitor gets smoke)
- **Alert fatigue prevention** - deduplicate same-event repeated alerts within 1 minute

### 4.6 Dashboard & Analytics
- **Live camera feed** from up to 4 cameras simultaneously
- **Event timeline** - chronological list of all detections
- **Search by event type** - filter by "fights," "intrusions," "fire"
- **Snapshots** - capture and download frame at alert moment
- **Analytics charts** - daily/weekly intrusion counts, peak times for crowd incidents

### 4.7 Mobile App
- **Live view** of 1-2 cameras in low-bandwidth mode
- **Instant alerts** with snapshot preview
- **Event playback** - rewind 30 seconds before detection
- **Arm/disarm** specific alerts (e.g., disable crowd detection during assembly)

---

## 5. Premium Features (Phase 2+)

### Fight Detection
- Recognize violent movements (swinging arms, falling bodies, rapid motion)
- Works even with partial occlusion

### Weapon Detection
- Detect visible knives, guns, or large objects used as weapons

### Helmet Detection
- Required for factories and construction sites
- Alert if worker enters dangerous zone without helmet

### PPE Detection
- Gloves, vest, mask compliance tracking
- Non-compliance alerts for workers in restricted areas

### Phone Usage Detection
- Detect student/employee using phone during class/work
- Configurable tolerance (e.g., allow during breaks)

### Sleeping Employee Detection
- Alert if security guard/staff member asleep during duty

### Uniform Detection
- Verify workers wear company uniform
- Flag civilians or unauthorized persons

### Face Recognition
- Employee attendance tracking
- VIP alerts (principal arrives on campus)
- Blacklist alerts (known offenders)
- Requires model training on school staff photos

### License Plate Recognition
- Automatic vehicle logging at gates
- Parking lot access control
- Stolen vehicle alerts

### Garbage & Water Leakage Detection
- Track litter accumulation for housekeeping
- Detect flooding or pipe leaks early

### Animal Detection
- Alert if dogs, monkeys, cattle enter premises
- Useful for school farms or rural campuses

---

## 6. Business Intelligence Features (Longer-term)

Beyond security, VisionGuard enables operational insights:

- **Peak hours analysis** - when are hallways busiest? When should staff break be?
- **Customer flow** (for future retail phase) - entry/exit counts, dwell time
- **Queue length tracking** - canteen, office, classroom wait times
- **Staff performance** - track if certain areas are patrolled regularly
- **Shelf occupancy** (retail phase) - which products running low
- **Cleaning alerts** - unmanned hallways at night for janitorial audits
- **Heatmaps** - visual overlay showing high-traffic zones

---

## 7. Non-Functional Requirements

### Reliability
- **Uptime:** 99.5% monthly
- **Detection latency:** <2 seconds from motion to alert
- **False positive rate:** <5% on person detection, <2% on critical alerts (fire, fight)
- **False negative rate:** <1% on fight/intrusion (safety-critical)

### Performance
- **Real-time processing:** Handle 8 camera streams simultaneously on edge hardware
- **Dashboard load time:** <2 seconds to load live view
- **Mobile app:** Functional on 2G data (compression, low-res streaming)

### Compliance
- **Privacy:** GDPR-compliant for EU data (future), DPDP Act for India
- **Data retention:** Automatic purge after 60 days unless manually archived
- **Audit logs:** Track all user actions in dashboard
- **Encryption:** TLS 1.3 for data in transit, AES-256 at rest

### Scalability
- **Dashboard:** Support 500 simultaneous users per instance
- **Database:** Support 10,000+ events per camera per day
- **Infrastructure:** Multi-region failover (Delhi, Mumbai)

### Security
- **Authentication:** Email + password + 2FA for web, biometric for mobile
- **Authorization:** Role-based access (Principal > Vice Principal > Security Staff > Viewing Only)
- **Camera credentials:** Encrypted vault, rotated monthly
- **API rate limiting:** 100 requests/minute per user

---

## 8. User Stories

### Story 1: Immediate Fight Detection
> As a **school principal**, I want to **receive a WhatsApp notification the moment a fight breaks out**, so that **I can intervene within 30 seconds and prevent serious injury**.

**Acceptance Criteria:**
- Notification arrives within 2 seconds of punch detected
- Notification includes: camera name, timestamp, 3-second video clip
- Link to live dashboard to see ongoing situation

### Story 2: Fire Alert
> As a **janitor**, I want to **receive an SMS alert if smoke is detected in my zone**, so that **I can evacuate immediately**.

**Acceptance Criteria:**
- SMS sent in <1 second of smoke detection
- Alert includes: location (hallway 3rd floor), timestamp
- Phone number configurable by principal

### Story 3: Crowd Control
> As a **principal**, I want to **know when more than 50 students gather in a single hallway during class hours**, so that **I can prevent crowding during assembly**.

**Acceptance Criteria:**
- Threshold configurable (25, 50, 100+)
- Time-based suppression (no alerts during lunch break)
- Daily report showing peak crowd times

### Story 4: Unauthorized Entry
> As a **security officer**, I want to **know instantly if someone enters the server room without swiping their ID**, so that **I can investigate potential theft**.

**Acceptance Criteria:**
- Restricted zone configurable via dashboard (draw polygon on camera view)
- Alert includes: entry timestamp, person count, camera angle
- 48-hour video clip archival for forensics

---

## 9. Success Metrics

### User Adoption
- **Target:** Install in 50 schools within 12 months
- **Metric:** Monthly active users per school (>3 staff accessing dashboard weekly)

### Product Quality
- **Detector acceptance:** report per-agent precision, recall, false alerts per camera-hour, delay and target-hardware latency from licensed annotated evaluation.
- **Alert relevance:** <2% false alarms per camera per day
- **Customer satisfaction:** NPS >50, <5% churn rate

### Revenue
- **Revenue:** not established; do not invent or forecast customer revenue as achieved.
- **Customer value:** not established until a paid pilot or signed commercial agreement exists.
- **Expansion revenue:** 30% of customers upgrade to premium packs

### Market
- **Market share:** Dominate 5% of school CCTV market in target cities
- **Brand awareness:** >60% of school principals in tier-1 cities know VisionGuard

---

## 10. Out of Scope (Phase 1)

- License plate recognition (Phase 2)
- Face recognition (Phase 2)
- Weapon detection (Phase 2)
- Cloud recording (use school's own storage initially)
- Integration with existing CCTV management systems (Phase 2)
- On-premise deployment (SaaS only)
- Custom model training per school (standardized models only)

---

## 11. Assumptions

1. Camera and codec compatibility must be assessed per pilot; no universal compatibility percentage is approved.
2. Schools have stable internet (>5 Mbps upload) for edge computer
3. Schools have backup power for edge AI computer during outages
4. Staff check WhatsApp regularly and enable notifications
5. Privacy and surveillance risks require purpose limitation, lawful processing, retention, access controls, audit and a correction/redress process in every market.

---

## 12. Risks & Mitigation

| Risk | Impact | Mitigation |
|------|--------|-----------|
| High false alarm rate damages trust | Critical | Invest in ML fine-tuning, allow staff to suppress false alerts, deploy with 30-day trial period |
| RTSP authentication complexity | High | Provide setup wizard, 1-click camera auto-discovery |
| Internet outage breaks alerts | High | Cache events locally on edge device, retry when online, 24-hour local buffer |
| Staff forget to enable notifications | Medium | Default to ON, daily digest if none triggered, gamification (security badges) |
| Privacy backlash from parents | Medium | Transparent privacy policy, data-deletion guarantee, no facial recognition in Phase 1 |
| Competitors copy features | Low | Focus on ease of installation (10 min vs 1 day for competitors), best WhatsApp UX |

---

## 13. Timeline & Phases

### Phase 1 (Months 1-3): MVP - Schools
- Person detection
- Intrusion + crowd detection
- Fire detection
- WhatsApp alerting
- Basic dashboard
- Mobile app (iOS/Android)

### Phase 2 (Months 4-6): Factories
- PPE detection
- Helmet detection
- License plate recognition
- Weapon detection
- Face recognition (basic)

### Phase 3 (Months 7-12): Retail & Expansion
- Customer counting
- Queue analytics
- Shelf occupancy
- Heatmaps
- Multi-camera tracking

---

## 14. Glossary

- **RTSP:** Real-Time Streaming Protocol (standard for IP cameras)
- **Edge AI:** AI processing on-device, not cloud
- **Bounding box:** Rectangle around detected object
- **False positive:** Alert triggered when no threat present
- **False negative:** Threat present but not detected
- **NPS:** Net Promoter Score (customer satisfaction metric)

---

## Appendix A: Sample Dashboard Mockup

```
┌─────────────────────────────────────────────────────────────┐
│ VisionGuard | Dashboard | Reports                            │
├─────────────────────────────────────────────────────────────┤
│ School: ABC Public School | Today: 15 Events                 │
├──────────────────┬──────────────────┬───────────────────────┤
│ LIVE FEEDS       │ EVENT TIMELINE   │ ANALYTICS             │
│ ┌──────────────┐ │ 14:32 Fight      │ Crowd Spikes: 6 times │
│ │ Gate 1       │ │ 13:45 Intrusion  │ Fire Alerts: 0        │
│ │ [VIDEO]      │ │ 13:12 Crowding   │ Intrusions: 2         │
│ └──────────────┘ │ 12:30 Person in  │ Peak: 14:30-14:45    │
│                  │ Restricted Zone  │                       │
│ ┌──────────────┐ │ 12:15 Fall       │                       │
│ │ Lab 2        │ │ (timestamp list) │                       │
│ │ [VIDEO]      │ │                  │                       │
│ └──────────────┘ │                  │                       │
│                  │ [Search box]     │                       │
│                  │ [Export report]  │                       │
└──────────────────┴──────────────────┴───────────────────────┘
```

---

**Document Owner:** Product Team  
**Next Review:** August 2026  
**Approved By:** [Founder names]
