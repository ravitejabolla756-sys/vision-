# VisionGuard AI - Backend Schema & Data Models

> [!IMPORTANT]
> **Vision OS V2 transition notice (29 July 2026):** This June 2026 document is
> historical planning material, not a current capability, price, accuracy, provider,
> compliance or launch commitment. Current authority is `MVP_SCOPE.md`,
> `ARCHITECTURE_V1.md`, `API_CONVENTIONS.md`, `SECURITY_RULES.md`,
> `IMPLEMENTATION_CHECKLIST.md`, `ROADMAP.md` and `VISION_OS_V2_CAPABILITY_AUDIT.md`.
> V2 contracts are in `VISION_OS_V2_CONTRACTS.md`. Unsupported features remain planned or absent.
**Version:** 1.0  
**Date:** June 2026  
**Database:** PostgreSQL 15  
**ORM:** SQLAlchemy 2.0

---

## 1. Database Design Principles

### Normalization & Performance
- **3NF compliant** for data integrity
- **Denormalization** where reads >> writes (event counts, camera status)
- **Indexes** on frequently queried columns (org_id, timestamp, camera_id)
- **Partitioning:** introduce only after measured volume and query evidence justify it; retention is policy-driven, not a fixed seven-year claim.

### Data Types
- **UUIDs** for all primary keys (distributed, non-sequential)
- **TIMESTAMP** with timezone for all timestamps (UTC)
- **JSONB** for flexible metadata (detection details, config)
- **INET** for IP addresses (native PostgreSQL type)
- **Camera-frame zones:** store normalized image coordinates between 0 and 1; do not use geographic PostGIS polygons.

### Audit & Compliance
- **Soft deletes** (deleted_at column) for GDPR compliance
- **Immutable audit trail** (audit_logs table, insert-only)
- **Data retention policies** (auto-delete events >90 days, unless archived)

---

## 2. Core Entities

### 2.1 Organizations (Schools)

```sql
CREATE TABLE organizations (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  name VARCHAR(255) NOT NULL,  -- "ABC Public School"
  email VARCHAR(255) UNIQUE NOT NULL,
  phone VARCHAR(20),
  address TEXT,
  city VARCHAR(100) NOT NULL,
  state VARCHAR(100),
  country VARCHAR(2) DEFAULT 'IN',
  
  -- Subscription
  plan VARCHAR(50) NOT NULL DEFAULT 'starter',
    -- 'starter' (4 cameras, basic alerts)
    -- 'professional' (8 cameras, all MVP features)
    -- 'enterprise' (unlimited, custom)
  subscription_status VARCHAR(50) DEFAULT 'active',
    -- 'active' | 'suspended' | 'canceled'
  subscription_start_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  subscription_end_date TIMESTAMP NOT NULL,
  camera_limit INT DEFAULT 4,
  
  -- Metadata
  logo_url VARCHAR(500),
  timezone VARCHAR(50) DEFAULT 'Asia/Kolkata',
  language VARCHAR(10) DEFAULT 'en',
  
  -- Audit
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  deleted_at TIMESTAMP NULL,
  
  INDEX (city),
  INDEX (subscription_status)
);

-- Trigger: Auto-update updated_at
CREATE TRIGGER update_organizations_timestamp
  BEFORE UPDATE ON organizations
  FOR EACH ROW
  EXECUTE FUNCTION update_timestamp();
```

**Rationale:**
- `subscription_status` + `subscription_end_date` → Enforce rate limiting for suspended orgs
- `camera_limit` → Prevents over-provisioning
- `timezone` → Alert scheduling (no alerts during midnight in user's timezone)
- `language` → Multi-language support (future)

---

### 2.2 Users (Staff)

```sql
CREATE TABLE users (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  org_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
  email VARCHAR(255) UNIQUE NOT NULL,
  password_hash VARCHAR(255) NOT NULL,
  
  -- Profile
  first_name VARCHAR(100) NOT NULL,
  last_name VARCHAR(100) NOT NULL,
  phone VARCHAR(20),
  
  -- Contact for alerts
  whatsapp_phone VARCHAR(20),  -- For WhatsApp notifications
  sms_phone VARCHAR(20),       -- For SMS notifications
  
  -- Mobile app
  push_tokens TEXT[] DEFAULT ARRAY[]::TEXT[],  -- Firebase tokens, multiple devices
  
  -- Role-based access
  role VARCHAR(50) NOT NULL,
    -- 'admin' (full access, can manage users)
    -- 'operator' (can view, dismiss, report)
    -- 'viewer' (read-only)
  
  -- Permissions
  camera_ids UUID[] DEFAULT ARRAY[]::UUID[],  -- null = all cameras
  
  -- Security
  mfa_enabled BOOLEAN DEFAULT false,
  mfa_secret VARCHAR(255),  -- TOTP secret (encrypted)
  mfa_backup_codes TEXT[],  -- For recovery (encrypted)
  last_login TIMESTAMP,
  login_attempt_count INT DEFAULT 0,
  login_locked_until TIMESTAMP,
  
  -- Audit
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  deleted_at TIMESTAMP NULL,
  
  UNIQUE (org_id, email),
  INDEX (org_id),
  INDEX (created_at)
);

-- Check: At least one contact method for alerts
ALTER TABLE users ADD CONSTRAINT check_alert_contact
  CHECK (whatsapp_phone IS NOT NULL OR sms_phone IS NOT NULL OR push_tokens != '{}');

-- Trigger: Hash password before insert
CREATE TRIGGER hash_password_insert
  BEFORE INSERT ON users
  FOR EACH ROW
  EXECUTE FUNCTION hash_password();
```

**Rationale:**
- `camera_ids` → Granular permissions (VP doesn't need to see all cameras)
- `push_tokens[]` → Support multiple devices per user
- `mfa_backup_codes` → User can recover if phone is lost
- `login_locked_until` → Rate limiting (5 failed attempts = 15 min lockout)

---

### 2.3 Cameras

```sql
CREATE TABLE cameras (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  org_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
  name VARCHAR(255) NOT NULL,  -- "Gate 1", "Lab 2"
  
  -- Connection
  rtsp_url VARCHAR(500) NOT NULL,  -- Encrypted at rest
  rtsp_username VARCHAR(255),      -- Encrypted
  rtsp_password VARCHAR(255),      -- Encrypted
  
  -- Camera details
  manufacturer VARCHAR(100),  -- Hikvision, Uniview, Dahua
  model VARCHAR(100),
  serial_number VARCHAR(255),
  
  -- Location
  location_name VARCHAR(255),  -- "Entrance Gate", "Science Lab"
  location_lat FLOAT,
  location_lng FLOAT,
  
  -- Status
  status VARCHAR(50) DEFAULT 'offline',
    -- 'online' | 'offline' | 'error' | 'degraded'
  last_heartbeat TIMESTAMP,
  last_error VARCHAR(500),  -- Last connection error message
  
  -- Configuration
  resolution_width INT DEFAULT 1280,
  resolution_height INT DEFAULT 720,
  fps INT DEFAULT 24,
  bitrate INT,  -- kbps (for edge bandwidth calculation)
  
  -- Health metrics
  avg_latency_ms INT DEFAULT 0,      -- Recent ping latency
  packet_loss_percent FLOAT DEFAULT 0,
  uptime_percent_7d FLOAT DEFAULT 100,
  
  -- Audit
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  deleted_at TIMESTAMP NULL,
  
  UNIQUE (org_id, name),
  INDEX (org_id, status),
  INDEX (last_heartbeat)
);

-- Trigger: Update status when heartbeat is >5 minutes old
CREATE TRIGGER update_camera_status_offline
  BEFORE INSERT OR UPDATE ON cameras
  FOR EACH ROW
  EXECUTE FUNCTION check_camera_heartbeat();
```

**Rationale:**
- `last_heartbeat` → Detect offline cameras
- `packet_loss_percent` → Quality metric (if >10%, alert school IT)
- `uptime_percent_7d` → Track reliability (contract SLA: 99.5%)
- RTSP credentials encrypted in DB, decrypted only in edge server

---

### 2.4 Zones (Restricted Areas, Hallways, etc.)

```sql
CREATE TABLE zones (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  camera_id UUID NOT NULL REFERENCES cameras(id) ON DELETE CASCADE,
  org_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
  name VARCHAR(255) NOT NULL,  -- "Staff Room", "Lab 2", "Gate Entry"
  
  -- Zone type determines behavior
  zone_type VARCHAR(50) NOT NULL,
    -- 'restricted' (no entry except after hours)
    -- 'parking' (vehicle only)
    -- 'corridor' (crowd detection)
    -- 'generic' (person counting)
  
  -- Geometry (PostGIS)
  polygon GEOMETRY(POLYGON, 4326) NOT NULL,  -- Lat/lng coordinates
  
  -- Rules
  loiter_detection_enabled BOOLEAN DEFAULT false,
  loiter_timeout_seconds INT DEFAULT 300,  -- 5 minutes
  
  intrusion_alert_enabled BOOLEAN DEFAULT true,
  intrusion_after_hours_only BOOLEAN DEFAULT false,  -- Alert only 6pm-6am
  
  -- Metadata
  created_by UUID REFERENCES users(id),
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  deleted_at TIMESTAMP NULL,
  
  UNIQUE (camera_id, name),
  INDEX (camera_id),
  INDEX (zone_type)
);

-- PostGIS index for fast polygon queries
CREATE INDEX zones_polygon_idx ON zones USING GIST(polygon);
```

**Example Zone Data:**
```sql
-- Staff Room (restricted after hours)
INSERT INTO zones (camera_id, name, zone_type, polygon, intrusion_after_hours_only)
VALUES (
  'cam_gate1'::uuid,
  'Staff Room',
  'restricted',
  ST_GeomFromText('POLYGON((28.75 77.10, 28.75 77.11, 28.76 77.11, 28.76 77.10, 28.75 77.10))', 4326),
  true
);

-- Main Hallway (crowd detection)
INSERT INTO zones (camera_id, name, zone_type, polygon, loiter_detection_enabled)
VALUES (
  'cam_hallway'::uuid,
  'Main Hallway',
  'corridor',
  ST_GeomFromText('POLYGON((28.74 77.09, 28.74 77.12, 28.77 77.12, 28.77 77.09, 28.74 77.09))', 4326),
  true
);
```

---

### 2.5 Events (Detections)

```sql
CREATE TABLE events (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  org_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
  camera_id UUID NOT NULL REFERENCES cameras(id) ON DELETE CASCADE,
  zone_id UUID REFERENCES zones(id) ON DELETE SET NULL,
  
  -- Detection
  type VARCHAR(50) NOT NULL,
    -- 'person' | 'fight' | 'fire' | 'smoke' | 'fall' | 'intrusion' | 'crowd' |
    -- 'loitering' | 'vehicle' | 'ppe_missing' | 'weapon' (Phase 2+)
  confidence FLOAT CHECK (confidence >= 0 AND confidence <= 1),  -- 0.0-1.0
  
  -- Timing
  timestamp TIMESTAMP NOT NULL,  -- When event occurred
  edge_received_at TIMESTAMP,    -- When edge server detected it
  cloud_received_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,  -- When API received it
  
  -- Media
  snapshot_s3_key VARCHAR(500),  -- s3://bucket/org_xyz/evt_abc/snapshot.jpg
  video_clip_s3_key VARCHAR(500),  -- s3://bucket/org_xyz/evt_abc/clip.mp4
  
  -- Metadata (flexible)
  metadata JSONB,
    -- {
    --   "person_count": 2,
    --   "movement_intensity": 0.85,  -- 0-1 scale
    --   "contact_detected": true,
    --   "bounding_boxes": [
    --     {"x": 100, "y": 200, "width": 50, "height": 100, "confidence": 0.94},
    --     {"x": 180, "y": 220, "width": 50, "height": 100, "confidence": 0.91}
    --   ]
    -- }
  
  -- User interaction
  dismissed_by UUID REFERENCES users(id) ON DELETE SET NULL,
  dismissed_at TIMESTAMP,
  dismiss_reason VARCHAR(255),  -- "false_alarm" | "handled" | "not_relevant"
  
  -- Alert delivery
  alert_sent BOOLEAN DEFAULT false,
  alert_sent_at TIMESTAMP,
  notification_ids UUID[],  -- Reference to notification_logs
  
  -- Archived
  archived BOOLEAN DEFAULT false,
  archived_at TIMESTAMP,
  
  -- Audit
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  
  UNIQUE (edge_server_id, timestamp),  -- Prevent duplicates from edge
  INDEX (org_id, timestamp DESC),
  INDEX (camera_id, type, timestamp DESC),
  INDEX (zone_id, timestamp DESC)
);

-- Partition by month for performance on 7-year archive
SELECT create_time_partition('events', 'timestamp', 'month');
```

**Rationale:**
- `timestamp` vs `cloud_received_at` → Track event latency (should be <2 sec)
- `metadata` JSONB → Store variable detection data without schema changes
- Partitioned by month → 7-year archive stays performant
- Index on `(org_id, timestamp DESC)` → Fast retrieval of recent events per school

---

### 2.6 Alert Rules

```sql
CREATE TABLE alert_rules (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  org_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
  name VARCHAR(255) NOT NULL,  -- "Fight Detection", "Fire Alert"
  
  -- Trigger
  event_type VARCHAR(50) NOT NULL,  -- 'fight', 'fire', etc.
  confidence_threshold FLOAT DEFAULT 0.7,  -- Only trigger if AI confidence >70%
  
  -- Scope
  camera_id UUID REFERENCES cameras(id) ON DELETE CASCADE,  -- null = all cameras
  zone_id UUID REFERENCES zones(id) ON DELETE SET NULL,
  
  -- Conditions (additional)
  condition_type VARCHAR(50),  -- 'crowd_threshold', 'time_window', etc.
  condition_value INT,  -- For crowd: min person count (e.g., 50)
  
  time_window_start INT DEFAULT 0,    -- Hour of day (0-23)
  time_window_end INT DEFAULT 23,
  include_weekends BOOLEAN DEFAULT true,
  
  -- Notifications
  enabled BOOLEAN DEFAULT true,
  notify_channels TEXT[] NOT NULL DEFAULT ARRAY['whatsapp'],
    -- 'whatsapp' | 'sms' | 'email' | 'push'
  notify_user_ids UUID[] NOT NULL,
  
  -- Deduplication
  suppress_duration_sec INT DEFAULT 60,  -- Don't send same alert within 60s
  
  -- Audit
  created_by UUID REFERENCES users(id),
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  deleted_at TIMESTAMP NULL,
  
  UNIQUE (org_id, name),
  INDEX (org_id, enabled),
  INDEX (event_type)
);
```

**Example Rules:**
```sql
-- Rule 1: Fight detection (high urgency)
INSERT INTO alert_rules 
(org_id, name, event_type, confidence_threshold, camera_id, enabled, 
 notify_channels, notify_user_ids, suppress_duration_sec)
VALUES (
  'org_xyz'::uuid,
  'Fight Detection',
  'fight',
  0.85,  -- Only high-confidence fights
  null,  -- All cameras
  true,
  ARRAY['whatsapp', 'email'],
  ARRAY['usr_principal'::uuid, 'usr_vp'::uuid],
  60  -- Don't repeat within 1 min
);

-- Rule 2: Crowd in hallway (school-specific)
INSERT INTO alert_rules 
(org_id, name, event_type, condition_type, condition_value, zone_id, 
 notify_channels, notify_user_ids, time_window_start, time_window_end)
VALUES (
  'org_xyz'::uuid,
  'Crowd in Main Hallway',
  'crowd',
  'crowd_threshold',
  50,  -- Alert if >50 people
  'zone_hallway'::uuid,
  ARRAY['dashboard'],  -- Dashboard only
  ARRAY['usr_vp'::uuid],
  9,  -- During school hours (9am-3pm)
  15
);

-- Rule 3: Fire (critical - no dedup)
INSERT INTO alert_rules 
(org_id, name, event_type, confidence_threshold, 
 notify_channels, notify_user_ids, suppress_duration_sec)
VALUES (
  'org_xyz'::uuid,
  'Fire Detection',
  'fire',
  0.70,  -- Lower confidence threshold (safety critical)
  ARRAY['whatsapp', 'sms', 'email', 'push'],
  ARRAY['usr_principal'::uuid, 'usr_vp'::uuid, 'usr_security'::uuid],
  30  -- Repeat every 30s (never suppress fire)
);
```

---

### 2.7 Notification Logs

```sql
CREATE TABLE notification_logs (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  org_id UUID NOT NULL REFERENCES organizations(id),
  event_id UUID REFERENCES events(id) ON DELETE CASCADE,
  alert_rule_id UUID REFERENCES alert_rules(id) ON DELETE SET NULL,
  user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  
  -- Delivery
  channel VARCHAR(50) NOT NULL,
    -- 'whatsapp' | 'sms' | 'email' | 'push'
  recipient VARCHAR(255),  -- Phone number or email
  status VARCHAR(50) DEFAULT 'queued',
    -- 'queued' | 'sending' | 'sent' | 'delivered' | 'failed' | 'bounced'
  
  -- Provider tracking
  provider VARCHAR(50),  -- 'twilio' (WhatsApp/SMS) | 'sendgrid' (email) | 'fcm' (push)
  external_id VARCHAR(255),  -- Provider's message ID
  
  -- Timing
  queued_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  sent_at TIMESTAMP,
  delivered_at TIMESTAMP,
  read_at TIMESTAMP,
  
  -- Error
  error_message VARCHAR(500),
  error_code VARCHAR(50),
  
  -- Audit
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  
  INDEX (org_id, created_at DESC),
  INDEX (event_id),
  INDEX (user_id, channel),
  INDEX (status)
);

-- Trigger: Log when notification is read (for push notifications)
CREATE TRIGGER mark_notification_read
  AFTER UPDATE ON notification_logs
  FOR EACH ROW
  EXECUTE FUNCTION log_notification_read();
```

**Tracking Workflow:**
```
queued → sending → sent → delivered → read
  |                         |            |
  └─────→ failed            └─→ bounced  └─→ never read (notification dismissed)
```

---

### 2.8 Audit Logs

```sql
CREATE TABLE audit_logs (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  org_id UUID NOT NULL REFERENCES organizations(id),
  user_id UUID REFERENCES users(id) ON DELETE SET NULL,
  
  -- Action
  action VARCHAR(255) NOT NULL,
    -- 'login' | 'create_alert_rule' | 'dismiss_event' | 'invite_user' | 'delete_camera'
  resource_type VARCHAR(100),
    -- 'event' | 'alert_rule' | 'user' | 'camera' | 'zone'
  resource_id VARCHAR(255),
  
  -- Changes
  old_values JSONB,
  new_values JSONB,
  
  -- Context
  ip_address INET,
  user_agent TEXT,
  
  -- Timestamp (immutable)
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  
  INDEX (org_id, created_at DESC),
  INDEX (user_id, created_at DESC),
  INDEX (action)
);

-- Never allow deletes or updates (immutable)
CREATE TRIGGER audit_immutable
  BEFORE UPDATE OR DELETE ON audit_logs
  FOR EACH ROW
  EXECUTE FUNCTION raise_immutable_error();
```

**Example Entries:**
```sql
-- User dismisses event
INSERT INTO audit_logs 
(org_id, user_id, action, resource_type, resource_id, new_values)
VALUES (
  'org_xyz'::uuid,
  'usr_principal'::uuid,
  'dismiss_event',
  'event',
  'evt_fight_001'::text,
  '{"dismissed_at": "2026-06-30T14:33:12Z", "dismiss_reason": "false_alarm"}'::jsonb
);

-- School upgrades plan
INSERT INTO audit_logs 
(org_id, action, resource_type, resource_id, old_values, new_values)
VALUES (
  'org_xyz'::uuid,
  'upgrade_plan',
  'organization',
  'org_xyz'::text,
  '{"plan": "professional", "camera_limit": 8}'::jsonb,
  '{"plan": "enterprise", "camera_limit": 99}'::jsonb
);
```

---

## 3. Supporting Tables

### 3.1 Invitations

```sql
CREATE TABLE invitations (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  org_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
  email VARCHAR(255) NOT NULL,
  role VARCHAR(50) NOT NULL,  -- 'admin' | 'operator' | 'viewer'
  camera_ids UUID[],  -- null = all cameras
  
  token VARCHAR(255) UNIQUE NOT NULL,  -- Secure token for signup link
  expires_at TIMESTAMP NOT NULL,
  claimed_at TIMESTAMP,
  claimed_by UUID REFERENCES users(id) ON DELETE SET NULL,
  
  created_by UUID REFERENCES users(id),
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  
  INDEX (org_id, created_at)
);

-- Auto-cleanup: Delete expired invitations older than 30 days
CREATE TRIGGER delete_expired_invitations
  AFTER UPDATE ON invitations
  FOR EACH ROW
  EXECUTE FUNCTION cleanup_invitations();
```

### 3.2 Billing Transactions

```sql
CREATE TABLE billing_transactions (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  org_id UUID NOT NULL REFERENCES organizations(id),
  
  -- Transaction
  type VARCHAR(50) NOT NULL,  -- 'invoice' | 'payment' | 'credit' | 'refund'
  amount DECIMAL(10, 2) NOT NULL,
  currency VARCHAR(3) DEFAULT 'INR',
  
  -- Subscription
  plan VARCHAR(50),
  billing_period_start DATE,
  billing_period_end DATE,
  
  -- Payment
  status VARCHAR(50),  -- 'pending' | 'succeeded' | 'failed'
  payment_method VARCHAR(50),  -- 'credit_card' | 'bank_transfer' | 'upi'
  external_payment_id VARCHAR(255),  -- Stripe, Razorpay reference
  
  description VARCHAR(500),
  notes JSONB,
  
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  
  INDEX (org_id, created_at DESC),
  INDEX (status)
);
```

### 3.3 Device Tokens (for push notifications)

```sql
CREATE TABLE device_tokens (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  org_id UUID NOT NULL REFERENCES organizations(id),
  
  token VARCHAR(500) NOT NULL,  -- Firebase Cloud Messaging token
  device_type VARCHAR(50),  -- 'ios' | 'android' | 'web'
  device_model VARCHAR(100),
  os_version VARCHAR(50),
  app_version VARCHAR(20),
  
  is_active BOOLEAN DEFAULT true,
  last_used TIMESTAMP,
  
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  
  UNIQUE (user_id, token),
  INDEX (user_id)
);

-- Trigger: Remove device token if 90 days inactive
CREATE TRIGGER cleanup_inactive_tokens
  AFTER UPDATE ON device_tokens
  FOR EACH ROW
  EXECUTE FUNCTION remove_inactive_tokens();
```

---

## 4. Views (Materialized)

### 4.1 Organization Summary

```sql
CREATE MATERIALIZED VIEW org_summary AS
SELECT
  o.id,
  o.name,
  o.plan,
  o.subscription_status,
  COUNT(DISTINCT c.id) as camera_count,
  COUNT(DISTINCT u.id) as user_count,
  COUNT(DISTINCT e.id) FILTER (WHERE e.timestamp > NOW() - INTERVAL '7 days') as events_7d,
  SUM(CASE WHEN c.status = 'online' THEN 1 ELSE 0 END) as cameras_online,
  AVG(CASE WHEN e.dismissed_by IS NOT NULL THEN 0 ELSE 1 END) * 100 as active_event_percent
FROM organizations o
LEFT JOIN cameras c ON o.id = c.org_id AND c.deleted_at IS NULL
LEFT JOIN users u ON o.id = u.org_id AND u.deleted_at IS NULL
LEFT JOIN events e ON o.id = e.org_id
WHERE o.deleted_at IS NULL
GROUP BY o.id;

-- Refresh daily
CREATE INDEX org_summary_id ON org_summary(id);
```

### 4.2 Event Summary by Camera

```sql
CREATE MATERIALIZED VIEW camera_event_summary AS
SELECT
  c.id,
  c.org_id,
  c.name,
  e.type,
  COUNT(*) as event_count,
  AVG(e.confidence) as avg_confidence,
  MAX(e.timestamp) as last_event_at
FROM cameras c
LEFT JOIN events e ON c.id = e.camera_id AND e.timestamp > NOW() - INTERVAL '7 days'
WHERE c.deleted_at IS NULL
GROUP BY c.id, c.org_id, c.name, e.type;

-- Index for fast queries by camera
CREATE INDEX camera_event_summary_idx ON camera_event_summary(org_id, id);
```

---

## 5. Indexes

### Critical Indexes for Performance

```sql
-- Events (frequently queried)
CREATE INDEX events_org_timestamp ON events(org_id, timestamp DESC);
CREATE INDEX events_camera_type_timestamp ON events(camera_id, type, timestamp DESC);
CREATE INDEX events_dismissed ON events(dismissed_by) WHERE dismissed_by IS NOT NULL;

-- Notifications (real-time delivery)
CREATE INDEX notification_logs_status ON notification_logs(status) WHERE status IN ('queued', 'sending');
CREATE INDEX notification_logs_event ON notification_logs(event_id);

-- Users (login, permission checks)
CREATE INDEX users_email ON users(email);
CREATE INDEX users_org_role ON users(org_id, role);

-- Cameras (status checks)
CREATE INDEX cameras_org_status ON cameras(org_id, status);
CREATE INDEX cameras_heartbeat ON cameras(last_heartbeat) WHERE status = 'offline';

-- Audit logs (compliance)
CREATE INDEX audit_logs_org_date ON audit_logs(org_id, created_at DESC);
CREATE INDEX audit_logs_user ON audit_logs(user_id, action);

-- Zones (geometry queries)
CREATE INDEX zones_polygon ON zones USING GIST(polygon);
```

---

## 6. Constraints & Validations

### Data Integrity

```sql
-- Organization constraints
ALTER TABLE organizations ADD CONSTRAINT check_plan
  CHECK (plan IN ('starter', 'professional', 'enterprise'));

ALTER TABLE organizations ADD CONSTRAINT check_subscription_status
  CHECK (subscription_status IN ('active', 'suspended', 'canceled'));

-- User constraints
ALTER TABLE users ADD CONSTRAINT check_role
  CHECK (role IN ('admin', 'operator', 'viewer'));

-- Camera constraints
ALTER TABLE cameras ADD CONSTRAINT check_status
  CHECK (status IN ('online', 'offline', 'error', 'degraded'));

ALTER TABLE cameras ADD CONSTRAINT check_resolution
  CHECK (resolution_width > 0 AND resolution_height > 0);

-- Event constraints
ALTER TABLE events ADD CONSTRAINT check_type
  CHECK (type IN ('person', 'fight', 'fire', 'smoke', 'fall', 'intrusion', 'crowd', 
                  'loitering', 'vehicle', 'ppe_missing', 'weapon'));

ALTER TABLE events ADD CONSTRAINT check_confidence
  CHECK (confidence >= 0 AND confidence <= 1);

-- Alert rule constraints
ALTER TABLE alert_rules ADD CONSTRAINT check_event_type
  CHECK (event_type IN ('person', 'fight', 'fire', 'smoke', 'fall', 'intrusion', 'crowd',
                        'loitering', 'vehicle', 'ppe_missing', 'weapon'));
```

---

## 7. Migration Strategy

### Version Control
```
migrations/
├── 001_initial_schema.sql         (orgs, users, cameras)
├── 002_add_events_table.sql       (events, zones)
├── 003_add_alerts.sql              (alert_rules, notification_logs)
├── 004_add_audit.sql               (audit_logs, invitations)
├── 005_partition_events.sql        (monthly partitioning)
├── 006_add_device_tokens.sql       (push notifications)
└── 007_add_materialized_views.sql  (performance)
```

### Deployment
```bash
# Run migrations in order
alembic upgrade head

# Rollback if needed
alembic downgrade -1
```

---

## 8. Performance Tuning

### Query Optimization Examples

```sql
-- BAD: Full table scan
SELECT * FROM events WHERE org_id = 'org_xyz' ORDER BY timestamp DESC LIMIT 20;

-- GOOD: Uses index
SELECT * FROM events 
WHERE org_id = 'org_xyz' AND timestamp > NOW() - INTERVAL '7 days'
ORDER BY timestamp DESC 
LIMIT 20;

-- BAD: Expensive join
SELECT e.*, c.name 
FROM events e
LEFT JOIN cameras c ON e.camera_id = c.id
WHERE e.type = 'fight';

-- GOOD: Index on type
SELECT e.id, e.type, e.confidence, e.timestamp 
FROM events e
WHERE e.type = 'fight' AND e.timestamp > NOW() - INTERVAL '30 days'
ORDER BY timestamp DESC;
```

### Connection Pooling
```python
# SQLAlchemy + PgBouncer
DATABASE_URL = "postgresql+psycopg://user:pass@pgbouncer:6432/visionguard"
engine = create_engine(
    DATABASE_URL,
    pool_size=20,        # Max connections in pool
    max_overflow=10,     # Additional connections if needed
    pool_recycle=3600,   # Recycle connections after 1 hour
    echo_pool=True       # Log pool events
)
```

---

## Appendix: SQL Utilities

### Create Time-Partitioned Table
```sql
-- Partition events by month for archival
-- Run once:
SELECT create_time_partition('events', 'timestamp', 'month');

-- Monthly partition cleanup (archive old data)
-- Run monthly:
DELETE FROM events 
WHERE timestamp < NOW() - INTERVAL '90 days'
  AND archived = false;

-- Vacuum after large deletes
VACUUM ANALYZE events;
```

### Backup & Restore
```bash
# Daily backup
pg_dump visionguard | gzip > backup_$(date +%Y%m%d).sql.gz

# Restore from backup
gunzip -c backup_20260630.sql.gz | psql visionguard

# Continuous archival to S3
pg_basebackup -h localhost -D - | aws s3 cp - s3://backups/visionguard_$(date +%s).tar.gz
```

---

**Document Owner:** Backend Engineering Team  
**Last Updated:** June 2026  
**Database Version:** PostgreSQL 15+
