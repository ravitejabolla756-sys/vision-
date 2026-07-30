# VisionGuard AI - Application Flow & User Journeys

> [!IMPORTANT]
> **Vision OS V2 transition notice (29 July 2026):** This June 2026 document is
> historical planning material, not a current capability, price, accuracy, provider,
> compliance or launch commitment. Current authority is `MVP_SCOPE.md`,
> `ARCHITECTURE_V1.md`, `API_CONVENTIONS.md`, `SECURITY_RULES.md`,
> `IMPLEMENTATION_CHECKLIST.md`, `ROADMAP.md` and `VISION_OS_V2_CAPABILITY_AUDIT.md`.
> V2 contracts are in `VISION_OS_V2_CONTRACTS.md`. Unsupported features remain planned or absent.
**Version:** 1.0  
**Date:** June 2026  
**Audience:** Product, Design, Engineering

---

## 1. Overview

This document defines the core user journeys through VisionGuard AI, including flows for:
- New user registration & onboarding
- Real-time alert detection & response
- Dashboard navigation & analytics
- Camera & alert configuration
- Multi-user staff management

---

## 2. New User Registration & Onboarding (15 min)

### 2.1 Signup Flow

```
START: School admin visits visionguard.ai
  ↓
[Landing page] Sees "Try for free" button
  ↓
DECISION: Has account?
  ├─ YES → [Login page] → Dashboard (2.2)
  └─ NO → [Signup page, Step 1]
  
[STEP 1: School Info]
  Fills:
  • School name* (ABC Public School)
  • Email* (principal@abcschool.com)
  • Phone* (9876543210)
  • City* (Delhi)
  • How many cameras? (8)
  
  Validation:
  ✓ Email domain verified (educationboard.gov.in)
  ✓ Phone: Valid Indian +91 number
  ✗ School not in database → "Add to list for verification"
  
  Clicks [Next]
  ↓
[STEP 2: Admin Account]
  Fills:
  • Principal name* (Rajesh Sharma)
  • Mobile number* (8674938201) [For WhatsApp alerts]
  • Create password* (8+ chars, 1 upper, 1 number)
  • Confirm password*
  
  Clicks [Create Account]
  ↓
[CONFIRMATION]
  Email sent to principal@abcschool.com
  "Verify your email to login"
  
  DECISION: Email clicked?
  ├─ YES (within 24h) → [Email verified]
  │   ↓
  │   Sends WhatsApp verification to 8674938201
  │   "VisionGuard: Confirm 123456"
  │   ↓
  │   DECISION: WhatsApp code entered?
  │   ├─ YES → [Account fully verified]
  │   │   ↓
  │   │   Redirect to [Camera Setup Wizard]
  │   │   ↓
  │   │   → 2.2 Camera Onboarding Begins
  │   └─ NO (10 min timeout) → SMS fallback with code
  │
  └─ NO (24h passed) → [Email resend prompt]
      Resend link or use phone to verify
```

### 2.2 Camera Onboarding Wizard (10 min)

Triggered immediately after account verification.

```
[STEP 1: Camera Discovery]
  "Let's find your cameras!"
  
  Subtitle: "VisionGuard will scan your network for IP cameras"
  
  [Start Network Scan] button
  
  Loading state:
  "Scanning 192.168.1.0/24 for RTSP devices..."
  Progress: ███░░░░░░ 30%
  
  Found cameras:
  ☑ 192.168.1.100 (Hikvision DS-2CD) → "Gate 1" (auto-named)
  ☑ 192.168.1.101 (Uniview IPC) → "Lab 2"
  ☑ 192.168.1.102 (Dahua) → "Hallway"
  ☐ 192.168.1.103 (Unknown)
  
  [Deselect all / Select all]
  [Next]
  ↓
[STEP 2: Camera Credentials]
  "Connect to your cameras"
  
  For each camera, user provides:
  • Username (admin / root)
  • Password (••••••••)
  • Protocol: RTSP / ONVIF / HTTP
  
  [Test Connection] → ✓ "Connected!" or ✗ "Failed: Check credentials"
  
  [Next]
  ↓
[STEP 3: Verify Connection]
  "Connecting to your edge device..."
  
  Creates VisionGuard.ini on school network
  Downloads Docker container to edge PC
  
  Progress:
  ✓ Camera 1 (Gate 1) - RTSP connected
  ⟳ Camera 2 (Lab 2) - Connecting...
  ○ Camera 3 (Hallway) - Pending
  
  Estimated time: 2-3 minutes
  
  Once all connected:
  ✓ All cameras online
  [Go to Dashboard] button appears
  ↓
[DASHBOARD FIRST-RUN]
  Shows live feeds from all 3 cameras (2x2 grid)
  
  Overlay banner:
  "Welcome! Your first camera is live.
   👉 Tap [Configure Alerts] to set up notifications"
  
  Bottom sheet: [Configure Alerts Now] [Skip for Later]
  ↓
[STEP 4: Alert Configuration (Optional)]
  "Which staff members should get alerts?"
  
  Shows form to invite staff:
  Email: [VP@abcschool.com]
  Role: [Admin ▼]
  Alert types: [✓ Fight ✓ Fire ✓ Intrusion]
  
  [+ Add Another] [Finish Setup]
  ↓
[SETUP COMPLETE]
  Celebration screen:
  "🎉 You're all set!
   
   Your cameras are now protected by VisionGuard AI.
   You'll receive alerts within seconds.
   
   [Go to Dashboard] [View Documentation]"
  ↓
END → User lands on Dashboard (Section 3)
```

---

## 3. Real-Time Alert Response Flow

### 3.1 Detection → Notification → Action

```
[EDGE AI SYSTEM]
  Processes RTSP stream from cameras in real-time
  
  YOLO detects two people at Gate 1 with rapid arm movements
  Confidence: 94%
  
  Action detected: "fight"
  ↓
[EVENT ENGINE]
  Checks deduplication window
  "Any fight in Gate 1 in last 60 seconds?" → NO
  
  Creates event record:
  {
    type: "fight",
    camera_id: "cam_gate1",
    confidence: 0.94,
    timestamp: "2026-06-30T14:32:45Z",
    zone_id: "entrance",
    snapshot: <base64 image>
  }
  
  Uploads to cloud
  ↓
[CLOUD EVENT PROCESSOR]
  Receives event from edge server
  
  Stores in DB:
  INSERT INTO events (...) VALUES (...)
  ↓
[ALERT RULE ENGINE]
  Queries alert rules:
  "WHERE event_type='fight' AND org_id=xyz AND enabled=true"
  
  Found rules:
  1. Fight Detection (all cameras, all staff, immediate)
  2. High-Confidence Threat (>90%, all notify channels)
  ↓
[NOTIFICATION SERVICE]
  For each rule matched:
  
  Rule 1: Notify Principal (8674938201) via WhatsApp
  → Enqueue: WHATSAPP_QUEUE
  
  Rule 1: Notify VP (9876543210) via Email
  → Enqueue: EMAIL_QUEUE
  
  Rule 2: Notify Security Officer (9123456789) via SMS + Push
  → Enqueue: SMS_QUEUE + PUSH_QUEUE
  
  ↓
[NOTIFICATION DELIVERY]
  
  WhatsApp (Twilio API):
  "🔴 FIGHT DETECTED at Gate 1
   Time: 2:32 PM
   Confidence: 94%
   [View Event in Dashboard]"
  → Message ID: msg_abc123
  → Status: DELIVERED (Timestamp: 2:32:05)
  
  Email (SendGrid):
  Subject: "URGENT: Fight detected at Gate 1"
  Body: (detailed HTML with snapshot, video link)
  → Status: SENT (Timestamp: 2:32:06)
  
  SMS (AWS SNS):
  "VisionGuard: FIGHT at Gate 1 (14:32). See app for details."
  → Status: DELIVERED (Timestamp: 2:32:04)
  
  Push Notification (FCM):
  {title: "Fight Detected", body: "Gate 1 - 94% confidence"}
  → Status: SENT (Timestamp: 2:32:03)
  
  ↓
[USER RECEIVES NOTIFICATIONS]
  
  On Desktop:
  1. Red banner slides down: "🔴 FIGHT DETECTED at Gate 1"
  2. Auto-scrolls to live Gate 1 feed
  3. Plays 1-sec alert sound (if enabled)
  
  On Mobile:
  1. Push notification pops up
  2. WhatsApp message arrives (instant)
  3. App icon badge shows "3" (active alerts)
  
  On WhatsApp:
  (Instant delivery, usually within 1 sec of detection)
```

### 3.2 Principal's Response (Dashboard)

```
Principal opens VisionGuard dashboard
  ↓
[ALERT CARD IN TIMELINE]
  Color: RED (critical)
  Displays:
  🥊 FIGHT DETECTED
  Gate 1 | 14:32 | Confidence: 94%
  
  Click to expand
  ↓
[EVENT DETAIL MODAL]
  Shows:
  • Snapshot of fight (3 frames: before, during, after)
  • 30-second video clip with scrubber
  • Metadata: 2 persons, contact likelihood high
  • Who was notified and when
  
  DECISION TREE:
  
  ├─ [Watch Video] 
  │  → HLS stream loads, plays 30-sec clip
  │  → Can rewind/fast-forward
  │  → Can speed up (2x) to review
  │
  ├─ [Dismiss]
  │  → Event marked as "handled"
  │  → Modal: "Why are you dismissing?"
  │     ☑ "I've already taken action"
  │     ☑ "False alarm - not a real fight"
  │     ☑ "Already resolved by staff"
  │  → AI learns from feedback
  │
  ├─ [Report]
  │  → Opens form:
  │     Event: [Fight at Gate 1 ▼]
  │     Severity: [High ▼]
  │     Action taken: [Separated students, informed parents]
  │     [Submit Report]
  │
  └─ [Do nothing]
     → Alert stays in timeline forever
     → Can be retrieved via search later
     
  ↓
[LOG EVENT]
  audit_logs INSERT:
  {
    user_id: principal_123,
    action: "dismiss_event",
    event_id: evt_fight_001,
    reason: "false_alarm",
    timestamp: "2026-06-30T14:33:12Z"
  }
```

### 3.3 Parallel Response: Security Officer's Action

```
Security Officer gets SMS: "FIGHT at Gate 1 (14:32)"
  ↓
[MOBILE APP]
  Opens push notification
  → Lands on Event Detail screen
  
  Sees:
  • Snapshot preview
  • "30-sec video clip available"
  
  [Watch Video] → Plays HLS stream
  
  Assesses: "Two students arguing, not fighting"
  
  Clicks [Dismiss]
  → Modal: "Why dismiss?"
  → Selects: "False alarm - too sensitive"
  
  [Dismiss] button
  ↓
[FEEDBACK LOGGED]
  false_positive counter incremented
  (When false positives > 5% in 7 days, alert confidence threshold auto-increases)
  
  ↓
[PRINCIPAL SEES UPDATE]
  Dashboard event card now shows:
  ✓ Security Officer dismissed as false alarm @ 14:33
  (Confidence in alert reduced from 94% → 85% for future training)
```

---

## 4. Dashboard Navigation Flow

### 4.1 Main Dashboard Landing

```
User logs in → Dashboard loads
  ↓
[LAYOUT]
  Left sidebar (fixed):
  - Logo
  - Nav: Dashboard | Alerts | Analytics | Cameras | Settings
  - User menu
  
  Main content area:
  - Top bar: Organization name | Alert count | User profile
  - 4-column grid:
    1. Live Feeds (2 cameras, swappable)
    2. Today's Events (timeline, scrollable)
    3. Key Metrics
    4. Quick Actions

  ↓
USER INTERACTIONS
  
  Scenario 1: User wants to see all cameras
  [+ Add More] in Live Feeds box
  → Modal opens with camera selection
  → Select "Lab 2" to swap Gate 1
  → Live feed updates in real-time
  
  Scenario 2: User sees event card, wants details
  Click event card
  → Event detail modal (see 3.2)
  
  Scenario 3: User wants to configure alerts
  [⚙️ Configure Alerts] button
  → Navigates to /alerts page
  → See Section 4.3
```

### 4.2 Alerts Page

```
/alerts route
  ↓
[HEADER]
  "Alert Rules"
  [+ Create New Alert] button
  
  ↓
[FILTER OPTIONS]
  Status: [All ▼] | [Enabled only] | [Disabled only]
  Event type: [All ▼] | [Fight] | [Fire] | [Intrusion]
  Sort by: [Name ▼] | [Created date] | [Last triggered]
  
  ↓
[ALERT RULES LIST]
  
  Card 1: Fight Detection
  ├─ Trigger: fight (90%+ confidence)
  ├─ Cameras: All (8)
  ├─ Notify: Principal, VP, Security
  ├─ Channels: WhatsApp, Email
  ├─ Cooldown: 1 min
  ├─ Status: 🟢 Enabled
  └─ Actions: [Edit] [Disable] [Test] [Delete]
  
  Card 2: Crowd in Hallway
  ├─ Trigger: crowd (>50 persons)
  ├─ Cameras: Hallway (1)
  ├─ Notify: VP
  ├─ Channels: Dashboard only
  ├─ Cooldown: 5 min
  ├─ Status: 🟢 Enabled
  └─ Actions: [Edit] [Disable] [Test] [Delete]
  
  ... more cards ...
  
  ↓
USER INTERACTION: Create New Rule
  Click [+ Create New Alert]
  ↓
  [MODAL: Create Alert Rule]
  Form fields:
  • Name: [_______] (required)
  • Trigger Event: [Fight ▼] (required)
    └─ Sub-option: [Confidence threshold] (if applicable)
  • Apply to cameras: [Checkboxes for all cameras]
  • Notify staff: [Checkboxes for users]
  • Notify via: [WhatsApp ☑] [Email ☑] [SMS] [Push]
  • Cooldown: [1 min ▼]
  • Schedule: [ ] Only during school hours
  
  [Save] [Cancel]
  
  ↓
  If valid:
  → POST /api/alerts (data)
  → Success toast: "Alert rule created"
  → Refresh alert list
  → New rule appears at top
  
  If invalid:
  → Red inline errors under each field
  → [Save] button disabled until fixed
```

### 4.3 Analytics Page

```
/analytics route
  ↓
[HEADER]
  "Analytics & Reports"
  Time range: [Last 7 days ▼] [Export CSV]
  
  ↓
[SUMMARY CARDS]
  Total Events | Avg/Day | Most Common Type | Unique Cameras
  87            | 12.4    | Person (45%)     | 7/8
  
  ↓
[TAB VIEW]
  [Events ▼] [Cameras] [Staff Performance] [Peak Times]
  
  → EVENTS TAB (default)
    Breakdown by type (horizontal bar chart):
    • Person detection: 39 (45%)
    • Crowd: 18 (21%)
    • Intrusion: 15 (17%)
    • Fall: 10 (11%)
    • Fire/Smoke: 5 (6%)
    
    Click bar → Filter event timeline to show only that type
  
  → CAMERAS TAB
    Performance by camera:
    Gate 1: 28 events (32%) | Uptime: 99.8%
    Lab 2: 18 events (21%) | Uptime: 98.5%
    ... more ...
    
    Click camera → Show all events for that camera
  
  → PEAK TIMES TAB
    Heatmap: Events per hour of day
    Most active: 2-4 PM (Assembly time)
    Least active: 12-1 PM (Lunch)
    
  ↓
  [Download Report as PDF]
  → POST /api/analytics/export
  → PDF generated: "VisionGuard_Report_2026-06-30.pdf"
  → Opens in new tab or downloads
```

### 4.4 Cameras Page

```
/cameras route
  ↓
[HEADER]
  "Cameras & Zones"
  [+ Add Camera] [Bulk Import] [Health Check All]
  
  ↓
[CAMERA CARDS]
  
  Card: Gate 1
  Status: 🟢 Online
  Location: Entrance Gate | IP: 192.168.1.100
  Last heartbeat: Just now
  Uptime: 99.8% (7 days)
  
  Zones configured:
  • Entrance (entry/exit zone) [edit]
  • Parking Lot (loitering detection) [edit]
  
  Actions: [Edit zones] [Test connection] [Settings] [Remove]
  
  Click [Edit zones] → Zone Editor Modal
  ├─ [Draw polygon on live feed]
  ├─ Zone name: [Entrance]
  ├─ Zone type: [Entry/Exit ▼] [Restricted] [Generic]
  ├─ Detection rules:
  │  ☑ Alert on entry
  │  ☑ Alert on loitering (>5 min)
  │  ☑ Count persons in zone
  └─ [Save] [Cancel]
  
  Card: Lab 2
  Status: 🔴 Offline (5 min ago)
  Location: Science Lab | IP: 192.168.1.101
  Connection error: "Authentication failed (401)"
  
  Actions: [Troubleshoot] [Edit zones] [Settings] [Remove]
  
  Click [Troubleshoot] → Guided troubleshooting
  ├─ "Is camera physically powered on?" [Yes] [No]
  ├─ "Can you ping 192.168.1.101 from edge server?"
  ├─ "Have you changed camera password recently?"
  ├─ [Update credentials] [Retry]
```

### 4.5 Settings Page

```
/settings route
  ↓
[TAB NAVIGATION]
  [Organization] [Staff & Roles] [Billing] [Security] [Integrations]
  
  → ORGANIZATION TAB
    Organization name: [ABC School]
    Email: [principal@abcschool.com]
    Phone: [9876543210]
    Address: [School address]
    [Save changes]
    
  → STAFF & ROLES TAB
    Users in organization:
    
    Principal (Admin)
    📧 principal@abcschool.com | 📱 8674938201 | [Edit] [Remove]
    
    Vice Principal (Operator)
    📧 vp@abcschool.com | 📱 8674938202 | [Edit] [Remove]
    
    Security Officer (Viewer)
    📧 security@abcschool.com | 📱 9123456789 | [Edit] [Remove]
    
    [+ Invite New Staff Member]
    → Modal:
       Email: [email@school.com]
       Role: [Operator ▼]
       Cameras access: [All] [Select specific]
       [Send invitation]
    
    → Invitation sent
    → User receives email with sign-up link
    → User signs up, sees only cameras principal allowed
  
  → BILLING TAB
    Current plan: Professional (8 cameras)
    ₹1,999/month (auto-renew on July 1, 2026)
    
    Usage: 8/8 cameras (at limit)
    
    [Upgrade to 16 cameras] ₹3,499/month
    [View billing history] [Download invoices]
    
  → SECURITY TAB
    ☑ Two-factor authentication (enabled)
    [Manage 2FA settings]
    
    Password last changed: 60 days ago
    [Change password]
    
    Active sessions: 3
    • This device (Chrome on Mac) - Last activity: Just now
    • Mobile app (iOS) - Last activity: 2 hours ago
    • [Logout from other sessions]
    
  → INTEGRATIONS TAB
    Connected services:
    ✓ WhatsApp (Twilio) - 234 alerts sent this month
    ✓ Email (SendGrid) - 156 alerts sent this month
    ✓ SMS (AWS SNS) - 89 alerts sent this month
    
    [Manage WhatsApp settings] [Test]
    [Manage Email settings] [Test]
    [Manage SMS settings] [Test]
    
    Coming soon: Slack, Microsoft Teams, Google Meet
```

---

## 5. Mobile App Flows

### 5.1 Login & Setup (Mobile)

```
User opens app for first time
  ↓
[SPLASH SCREEN]
  VisionGuard logo + loading spinner
  (2 seconds)
  ↓
[LOGIN SCREEN]
  Email: [____@school.com]
  Password: [••••••]
  [Sign in] [Sign up] [Forgot password]
  ↓
[TWO-FACTOR AUTH]
  "Enter 6-digit code sent to 8674938201"
  [_ _ _ _ _ _]
  [Verify]
  
  OR
  
  [Use authenticator app]
  ↓
[HOME TAB]
  Dashboard preview:
  - 3 active alerts (expandable)
  - 8 cameras online
  - Quick access to latest events
```

### 5.2 Mobile Alert Handling

```
Background:
App receives push notification from FCM
  "🔴 FIGHT DETECTED - Gate 1"
  
User sees notification banner on phone
  ↓
[USER TAPS NOTIFICATION]
  App opens (foreground or background)
  ↓
[ALERTS TAB OPENS]
  Shows event card in list
  Color: Red
  Icon: 🥊
  "FIGHT DETECTED"
  "Gate 1 | 14:32"
  
  ↓
[USER TAPS EVENT CARD]
  Expands to full screen modal
  ├─ Snapshot (large preview)
  ├─ [▶ Play 30-sec video]
  ├─ Metadata:
  │  • 2 persons, rapid motion
  │  • Confidence: 94%
  │
  └─ [Dismiss] [False Alarm] [Full Replay]
  
  ↓
[USER SWIPES TO LIVE CAMERA VIEW]
  (Swipe left/right between alert detail and live feed)
  Shows Gate 1 live feed (HLS, low-bitrate on cellular)
  Audio enabled (can hear surroundings)
  
  ↓
[USER TAKES ACTION]
  Option A: [Dismiss] → Event archived
  Option B: [Call security officer] → Phone dialer
  Option C: [Go back to dashboard] → Navigate to web app
```

### 5.3 Mobile Navigation

```
Bottom tab bar (always visible):
[🏠 Home] [⚠️ Alerts] [🎥 Cameras] [👤 Profile]

HOME TAB:
  Overview of all cameras
  - 3 active alerts (collapsible list)
  - Camera status (8/8 online)
  - Last 5 events (scrollable)
  - Quick action buttons

ALERTS TAB:
  Chronological list of all events
  [Filter ▼] [Search]
  
  Grouped by date:
  TODAY
  • 14:32 🥊 Fight - Gate 1
  • 13:45 🚨 Intrusion - Staff Room
  • 13:12 👥 Crowd - Hallway
  
  YESTERDAY
  • 09:12 🔥 Fire - Lab 2
  • 08:45 ✓ Person - Gate 1

CAMERAS TAB:
  [Live view of primary camera - full screen]
  
  Bottom sheet:
  [Gate 1 ▼] (tap to switch cameras)
  Status: 🟢 Online
  Zones: [Entrance] [Parking] [Restricted]
  
  [⏸️ Pause alerts] [Settings]

PROFILE TAB:
  User name: Principal Rajesh
  School: ABC Public School
  Role: Admin
  [Edit profile]
  [Billing]
  [Settings]
  [Logout]
```

---

## 6. Onboarding & First Run Experience

### 6.1 Metrics & Benchmarks

```
Successful first-run completion:
Goal: 80% of new schools complete full setup within 7 days

Checkpoint metrics:
1. Account created: 100% (baseline)
2. Email verified: 95% (5% churn at this step)
3. Cameras added: 85% (10% churn: "don't have RTSP-compatible cameras")
4. First alert received: 80% (5% churn: system not deployed yet)

Critical friction points to monitor:
- Camera credential entry (30% user confusion)
- Network setup (IP camera not on same subnet as edge PC)
- WhatsApp verification (5% phone number errors)
```

### 6.2 Guided Tour (Tooltips)

```
First login dashboard shows interactive tour:

Step 1: Live Feeds
  "These are your school's cameras.
   Click a camera to go full-screen.
   [Next] [Skip tour]"

Step 2: Event Timeline
  "New threats appear here instantly.
   Click an event to see video and details.
   [Next] [Skip tour]"

Step 3: Configure Alerts
  "Tell us which staff should get alerts
   and what kind (fights, fire, etc).
   [Configure now] [Skip tour]"

Step 4: Mobile App
  "Get push notifications on your phone
   at https://visionguard.app.link
   [Next] [Skip tour]"

End: "You're all set! Dismiss this guide anytime."
```

---

## 7. Error Handling & Recovery

### 7.1 Network Errors

```
User action: [Save alert rule] while offline
  ↓
No internet connection
  ↓
[ERROR TOAST]
  "No internet connection"
  [Retry] [Cancel]
  
  ↓
[USER CLICKS RETRY]
  Attempts POST again (max 3 retries, exponential backoff)
  ↓
  If connection restored:
    ✓ POST succeeds
    ✓ "Alert rule created" toast
  
  If still offline:
    ✗ "Check your connection and try again"
    ✓ [Save draft locally] (for later sync)
```

### 7.2 Authentication Errors

```
JWT token expires while user is in dashboard
  ↓
API request returns 401 Unauthorized
  ↓
[SESSION EXPIRED TOAST]
  "Your session has expired"
  [Log in again]
  
  ↓
[LOGIN SCREEN APPEARS]
  User re-enters credentials
  
  ↓
  If correct:
    ✓ New JWT issued
    ✓ Redirect back to dashboard
  
  If incorrect:
    ✗ "Invalid email or password"
```

### 7.3 Camera Offline Recovery

```
Edge AI detects camera offline (no RTSP response for 30 sec)
  ↓
[EVENT TRIGGER]
  type: "camera_status_change"
  status: "offline"
  
  ↓
[DASHBOARD UPDATE]
  Camera card:
  Lab 2 | 🔴 Offline (last seen 1 min ago)
  
  ↓
[ALERT RULE CHECK]
  Does "camera_offline" rule exist?
  
  If yes:
  → Notify principal: "Lab 2 camera offline"
  
  ↓
[RETRY LOGIC]
  Edge AI retries connection every 10 seconds
  
  When camera comes back online:
  ✓ Camera card turns green
  ✓ Toast: "Lab 2 is back online"
  ✓ Auto-recovery, no action needed
```

---

## 8. State Management & Data Flow

### 8.1 Real-Time Updates (WebSocket)

```
Client connections:
• Web dashboard: 1 persistent WebSocket per browser tab
• Mobile app: 1 persistent WebSocket per app session
• Edge server: 1 persistent WebSocket to cloud

Data subscriptions:
- Dashboard subscribes to:
  • events (org_id=xyz)
  • camera_status (org_id=xyz)
  • user_activity (org_id=xyz)

Event arrives at cloud:
  1. Stored in PostgreSQL
  2. Published to Redis topic: "events:org_xyz"
  3. WebSocket server broadcasts to all connected clients
  4. Dashboard delivery latency is measured end to end and is not guaranteed by this historical flow.

Live feed subscription:
- Mobile app subscribes to: camera:cam_gate1:hls_url
- Cloud responds with current HLS playback URL
- Mobile switches to live view (low-latency)
```

### 8.2 Local State (Mobile)

```
Redux store (mobile app):
{
  auth: {
    user_id: "usr_123",
    token: "eyJhbGc...",
    role: "admin",
    org_id: "org_xyz"
  },
  cameras: [
    {
      id: "cam_gate1",
      name: "Gate 1",
      status: "online",
      hls_url: "https://..."
    }
  ],
  alerts: [
    {
      id: "evt_fight_001",
      type: "fight",
      timestamp: 1234567890,
      dismissed: false
    }
  ],
  ui: {
    activeTab: "alerts",
    selectedCamera: "cam_gate1",
    showVideoModal: true
  }
}

Actions dispatched:
- FETCH_CAMERAS_SUCCESS
- RECEIVE_EVENT
- DISMISS_EVENT
- SWITCH_CAMERA
```

---

## 9. Accessibility Flows

### 9.1 Keyboard Navigation (Web)

```
User navigates with Tab key only:
1. Tab → Focus on [Sign In] button
2. Shift+Tab → Focus on [Forgot Password] link
3. Tab through form fields (email, password)
4. Tab → Focus [Sign In] button (outlined)
5. Enter → Submit login

On dashboard:
1. Tab cycles through: [Camera cards] → [Event timeline] → [Quick actions]
2. Arrow keys: Navigate within event list
3. Enter: Open event modal
4. Escape: Close modal
5. Alt+A: Quick access to Alerts page (skip navigation)
```

### 9.2 Screen Reader Experience (NVDA)

```
User opens dashboard with screen reader:
1. "VisionGuard dashboard, main heading"
2. "Navigation: Dashboard, Alerts, Analytics, Cameras, Settings"
3. "Alert banner, critical: Fight detected in Gate 1, high confidence"
4. "Live feeds region, 2 cameras online"
5. "Gate 1 camera, status online, last updated 2 minutes ago"
6. "Event timeline, 3 events today, list of 3 items"
7. "Fight detected, confidence 94%, time 14:32, button, dismiss"
```

---

## Appendix: Quick Reference

### Page Routes
```
/                          → Landing (redirect to /dashboard if logged in)
/auth/login                → Login screen
/auth/signup               → Signup flow
/auth/verify-email         → Email verification
/dashboard                 → Main dashboard
/alerts                    → Alert rules management
/analytics                 → Analytics & reports
/cameras                   → Camera management & zone editor
/settings/*                → Settings (organization, users, billing)
/404                       → Not found
```

### Event Types
```
person          → Person detected in frame
fight           → Violent altercation detected
fall            → Person fell down
crowd           → >X people in zone
intrusion       → Unauthorized entry to restricted zone
fire            → Fire/flames detected
smoke           → Smoke detected
loitering       → Person in zone >5 minutes
vehicle         → Vehicle entered zone (Phase 2)
ppe_missing     → Worker without PPE (Phase 2)
weapon          → Weapon detected (Phase 2)
```

### User Roles
```
Admin           → Full access (create rules, invite staff, billing)
Operator        → View all cameras, dismiss alerts, create reports
Viewer          → View only (no permission to change settings)
```

---

**Document Owner:** Product Team  
**Last Updated:** June 2026  
**Next Review:** August 2026
