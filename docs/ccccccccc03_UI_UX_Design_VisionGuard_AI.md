# VisionGuard AI - UI/UX Design Document

> [!IMPORTANT]
> **Vision OS V2 transition notice (29 July 2026):** This June 2026 document is
> historical planning material, not a current capability, price, accuracy, provider,
> compliance or launch commitment. Current authority is `MVP_SCOPE.md`,
> `ARCHITECTURE_V1.md`, `API_CONVENTIONS.md`, `SECURITY_RULES.md`,
> `IMPLEMENTATION_CHECKLIST.md`, `ROADMAP.md` and `VISION_OS_V2_CAPABILITY_AUDIT.md`.
> V2 contracts are in `VISION_OS_V2_CONTRACTS.md`. Unsupported features remain planned or absent.
**Version:** 1.0  
**Date:** June 2026  
**Design Tool:** Figma  
**Audience:** Product, Design, Frontend Engineers

---

## 1. Design Philosophy

### Core Principles
1. **Clarity Over Complexity** - A principal with no tech background should understand alerts in 2 seconds
2. **Urgency Reflected in Design** - Critical alerts (fire, fight) use red/orange, less urgent use yellow
3. **Mobile-First Responsive** - 60% of users check alerts on WhatsApp; dashboard is secondary
4. **Trust Through Transparency** - Show confidence scores, snapshots, 30-sec video clips to prove what AI detected
5. **Minimal False Alarms** - One-tap dismiss + explain (e.g., "Person jumped, not fell") to build credibility

### Color Palette

| Role | Color | Usage |
|------|-------|-------|
| **Critical** | Red (#D32F2F) | Fire, weapon, fight, critical intrusion |
| **Warning** | Orange (#F57C00) | Smoke, unusual activity, unauthorized entry |
| **Info** | Blue (#1976D2) | Person detected, general alerts |
| **Success** | Green (#388E3C) | Camera online, alert dismissed |
| **Neutral** | Gray (#757575) | Offline cameras, archived events |
| **Primary** | Navy (#0D47A1) | Buttons, headers |
| **Secondary** | Teal (#00897B) | Secondary actions, enabled toggles |

### Typography

| Element | Font | Size | Weight |
|---------|------|------|--------|
| Logo | Inter | 24px | Bold |
| Page title | Inter | 28px | Bold |
| Section header | Inter | 20px | Semibold |
| Body text | Inter | 14px | Regular |
| Caption/hint | Inter | 12px | Regular |
| Alert title | Inter | 16px | Semibold |
| Alert time | Inter | 12px | Light gray |

### Spacing & Layout
- Grid: 8px baseline
- Margin: 16px, 24px, 32px (multiples of 8)
- Padding: 12px, 16px, 24px (multiples of 4)
- Border radius: 4px (standard), 8px (cards)

---

## 2. Web Dashboard

### 2.1 Login & Signup

#### Login Screen
```
┌─────────────────────────────────────┐
│                                     │
│         VisionGuard AI              │
│      [Lock icon]                    │
│                                     │
│  ┌───────────────────────────────┐  │
│  │ Email                         │  │
│  │ [email@school.com]            │  │
│  └───────────────────────────────┘  │
│                                     │
│  ┌───────────────────────────────┐  │
│  │ Password                      │  │
│  │ [••••••••]           [👁 show]│  │
│  └───────────────────────────────┘  │
│                                     │
│  [ ] Remember me                    │
│                                     │
│  ┌───────────────────────────────┐  │
│  │     Sign In                   │  │
│  │   [Loading spinner...]        │  │
│  └───────────────────────────────┘  │
│                                     │
│  ───────── OR ──────────            │
│                                     │
│  [ Sign up ] [ Forgot password ]    │
│                                     │
└─────────────────────────────────────┘
```

**Flow:**
- Email required (school domain optional)
- Password validation: 8+ chars, 1 uppercase, 1 number
- "Remember me" → 30-day token
- 2FA prompt if enabled
- Error states: Red text below field, red border

#### Signup Screen
```
Page 1: School Info
  - School name*
  - Email* (domain auto-checked against known schools)
  - Phone*
  - City* (dropdown: Delhi, Mumbai, Bangalore, etc)
  - How many cameras? (dropdown: 4, 8, 16, 24+)
  [Next]

Page 2: Admin Account
  - Principal name*
  - Mobile number (for WhatsApp alerts)*
  - Password*
  - Confirm password*
  [Create Account]
```

---

### 2.2 Dashboard - Main Screen

#### Layout (4-column grid)
```
┌──────────────────────────────────────────────────────────────────────┐
│ VisionGuard AI  [ABC School]  [Alerts: 3]  [👤 Principal]  [⚙ Menu] │
├──────────────────────────────────────────────────────────────────────┤
│                                                                      │
│ ┌─ LIVE FEEDS ───────────────┬─ TODAY'S EVENTS ────────────────────┐
│ │                            │                                      │
│ │ ┌──────────────┐           │  14:32 🥊 FIGHT DETECTED           │
│ │ │              │  Gate 1   │     High School Corridor           │
│ │ │              │ [Online]  │     Confidence: 94%                │
│ │ │   [LIVE]     │           │     [View]  [Dismiss]  [Report]   │
│ │ │              │           │                                    │
│ │ │              │           │  ─────────────────────────────────  │
│ │ └──────────────┘           │  13:45 🚨 INTRUSION DETECTED      │
│ │                            │     Staff Room (after hours)      │
│ │ ┌──────────────┐           │     Confidence: 89%               │
│ │ │              │ Lab 2     │     [View]  [Dismiss]  [Report]  │
│ │ │              │ [Online]  │                                    │
│ │ │   [LIVE]     │           │  ─────────────────────────────────  │
│ │ │              │           │  13:12 👥 CROWD DETECTED          │
│ │ │              │           │     Main Hallway (120 persons)    │
│ │ └──────────────┘           │     Confidence: 91%               │
│ │                            │     [View]  [Dismiss]  [Report]  │
│ │ [+ Add more cameras]       │                                    │
│ └────────────────────────────┴────────────────────────────────────┘
│                                                                      │
│ ┌─ KEY METRICS ──────────────┬─ QUICK ACTIONS ────────────────────┐
│ │                            │                                    │
│ │ 🎥 Cameras Online: 8/8     │ [📋 View All Events]              │
│ │ 🔴 Active Alerts: 3        │ [⚙️  Configure Alerts]             │
│ │ 📊 Events Today: 12        │ [📊 Analytics]                     │
│ │ 🟢 System Health: 99.2%    │ [👥 Staff Management]             │
│ │                            │                                    │
│ └────────────────────────────┴────────────────────────────────────┘
│                                                                      │
└──────────────────────────────────────────────────────────────────────┘
```

**Interactions:**
- Live feed box: Click to expand full-screen (HLS stream, low-latency)
- Event card: Hover to show snapshot preview (thumbnail)
- Dismiss: 1-click with optional "This was a false alarm" feedback
- Green/Red status indicators auto-update (WebSocket)
- "+" Add cameras → opens camera discovery wizard

---

### 2.3 Event Details Modal

Triggered by clicking an event card:

```
┌────────────────────────────────────────────────────────┐
│ Event Details                                     [✕]   │
├────────────────────────────────────────────────────────┤
│                                                        │
│ Type: 🥊 FIGHT DETECTED                               │
│ Camera: Gate 1                                         │
│ Time: Today, 2:32 PM                                  │
│ Confidence: 94%  [████████░░] (very high)             │
│                                                        │
│ ┌────────────────────────────────────────────────────┐ │
│ │ [Snapshot from 30 seconds before]                  │ │
│ │                                                    │ │
│ │         [Play 30-second video clip]                │ │
│ │              ▶️ [Buffering...]                     │ │
│ │                                                    │ │
│ └────────────────────────────────────────────────────┘ │
│                                                        │
│ Detection Details:                                     │
│ • Persons involved: 2                                  │
│ • Rapid motion detected: Yes                           │
│ • Contact likelihood: High                             │
│ • Alert sent to: Principal, VP                         │
│                                                        │
│ Actions:                                               │
│ [ Dismiss ]  [ Not a fight, feedback ]  [ Report ]     │
│                                                        │
│ ─────────────────────────────────────────────────────  │
│ Notifications Sent:                                    │
│ ✓ WhatsApp to 8674938201 @ 2:32:05 PM                 │
│ ✓ Dashboard notification                              │
│ ✗ Email: No alert rule configured                     │
│                                                        │
└────────────────────────────────────────────────────────┘
```

---

### 2.4 Analytics Page

```
┌──────────────────────────────────────────────────────┐
│ Analytics                                            │
├──────────────────────────────────────────────────────┤
│                                                      │
│ Time Range: [Last 7 days ▼]  [Export CSV]           │
│                                                      │
│ ┌──────────────┬──────────────┬──────────────────┐   │
│ │ Total Events │ Avg/Day      │ Most Common      │   │
│ │ 87           │ 12.4         │ Person Detection │   │
│ │              │              │ (45%)            │   │
│ └──────────────┴──────────────┴──────────────────┘   │
│                                                      │
│ Event Breakdown:                                     │
│  Person Detection: 39 (45%) [████████░░░░░░░░░░░]   │
│  Crowd: 18 (21%) [████░░░░░░░░░░░░░░░░░░░]           │
│  Intrusion: 15 (17%) [███░░░░░░░░░░░░░░░░░░░]        │
│  Fall: 10 (11%) [██░░░░░░░░░░░░░░░░░░░░░░░]          │
│  Fire/Smoke: 5 (6%) [█░░░░░░░░░░░░░░░░░░░░░░░]       │
│                                                      │
│ Peak Times (Hourly Breakdown):                       │
│ ┌────────────────────────────────────────────────┐   │
│ │                              ╱╲                │   │
│ │              ╱╲      ╱╲╱╲    ╱  ╲   ╱╲         │   │
│ │          ╱╲ ╱  ╲    ╱    ╲╱      ╲ ╱  ╲       │   │
│ │         ╱  ╱    ╲╱                 ╱    ╲╱     │   │
│ │ 8am    12pm    3pm      6pm      9pm           │   │
│ │ Peak: 2-4 PM (Assembly time)                  │   │
│ └────────────────────────────────────────────────┘   │
│                                                      │
│ By Camera:                                           │
│  Gate 1: 28 events (32%)                             │
│  Lab 2: 18 events (21%)                              │
│  Hallway: 15 events (17%)                            │
│  Staff Room: 12 events (14%)                         │
│  Others: 14 events (16%)                             │
│                                                      │
│ [Download Report]  [Share with Principal]            │
│                                                      │
└──────────────────────────────────────────────────────┘
```

---

### 2.5 Camera Management Page

```
┌──────────────────────────────────────────────────────┐
│ Cameras & Zones                                      │
├──────────────────────────────────────────────────────┤
│ [+ Add Camera]                  [Search...]          │
│                                                      │
│ ┌─ Gate 1 ────────────────────────────────────────┐  │
│ │ Status: 🟢 Online                              │  │
│ │ Location: Entrance Gate                        │  │
│ │ IP: 192.168.1.100                              │  │
│ │ Connection: RTSP (rtsp://...)                   │  │
│ │ Last heartbeat: Just now                       │  │
│ │                                                │  │
│ │ Zones (click to edit):                         │  │
│ │  • Entrance (entry/exit zone)                  │  │
│ │  • Parking Lot (loitering detection)           │  │
│ │  • Vehicle Zone (vehicle tracking)             │  │
│ │                                                │  │
│ │ [Edit zones]  [Test connection]  [Remove]      │  │
│ └────────────────────────────────────────────────┘  │
│                                                      │
│ ┌─ Lab 2 ────────────────────────────────────────┐  │
│ │ Status: 🔴 Offline (last seen 5 min ago)      │  │
│ │ Location: Science Lab                         │  │
│ │ IP: 192.168.1.101                              │  │
│ │ Connection: RTSP (authentication failed)       │  │
│ │                                                │  │
│ │ [Troubleshoot]  [Edit zones]  [Remove]         │  │
│ └────────────────────────────────────────────────┘  │
│                                                      │
│ [+ Add Camera] (8/8 limit reached - upgrade?)       │
│                                                      │
└──────────────────────────────────────────────────────┘
```

---

### 2.6 Alert Configuration Page

```
┌──────────────────────────────────────────────────────┐
│ Alert Rules                                          │
├──────────────────────────────────────────────────────┤
│ [+ Create New Alert]                                 │
│                                                      │
│ ┌─ Fight Detection ──────────────────────────────┐   │
│ │ Trigger: Any fight detected (90%+ confidence) │   │
│ │ Cameras: All                                  │   │
│ │ Notify: Principal, VP, Security Officer      │   │
│ │ Via: WhatsApp, Email                         │   │
│ │ Cooldown: 1 minute (deduplicate)             │   │
│ │ Status: 🟢 Enabled                            │   │
│ │                                               │   │
│ │ [Edit]  [Disable]  [Test]  [Delete]          │   │
│ └───────────────────────────────────────────────┘   │
│                                                      │
│ ┌─ Crowd in Hallway ─────────────────────────────┐   │
│ │ Trigger: >50 persons in hallway               │   │
│ │ Cameras: Gate 1, Hallway (2 cameras)         │   │
│ │ Notify: VP (only during class hours)         │   │
│ │ Via: Dashboard only (silent)                 │   │
│ │ Cooldown: 5 minutes                          │   │
│ │ Status: 🟢 Enabled                            │   │
│ │                                               │   │
│ │ [Edit]  [Disable]  [Test]  [Delete]          │   │
│ └───────────────────────────────────────────────┘   │
│                                                      │
│ ┌─ Fire Detection ───────────────────────────────┐   │
│ │ Trigger: Smoke or fire detected (70%+)       │   │
│ │ Cameras: All                                  │   │
│ │ Notify: Principal, Fire Brigade              │   │
│ │ Via: WhatsApp, SMS, Email, Push              │   │
│ │ Cooldown: 30 seconds (never deduplicate)    │   │
│ │ Status: 🟢 Enabled                            │   │
│ │                                               │   │
│ │ [Edit]  [Disable]  [Test]  [Delete]          │   │
│ └───────────────────────────────────────────────┘   │
│                                                      │
└──────────────────────────────────────────────────────┘
```

**Modal: Create/Edit Alert**
```
┌─────────────────────────────────────────┐
│ Create New Alert                   [✕]   │
├─────────────────────────────────────────┤
│                                         │
│ Alert Name:                             │
│ [_________________]                     │
│                                         │
│ Trigger Event:                          │
│ [Fight ▼]                               │
│ Sub-option (if applicable):             │
│ [Any severity ▼]                        │
│                                         │
│ Apply To Cameras:                       │
│ ☑ Gate 1                                │
│ ☑ Lab 2                                 │
│ ☐ Hallway (disabled = no cameras left)  │
│ [Select All / Deselect All]             │
│                                         │
│ Notify Staff:                           │
│ ☑ Principal (8674938201)               │
│ ☑ VP (8674938202)                      │
│ ☐ Security Officer (no phone listed)    │
│                                         │
│ Notify Via:                             │
│ ☑ WhatsApp    ☑ Email                   │
│ ☑ SMS         ☑ Push notification       │
│                                         │
│ Suppress Duplicate Alerts:              │
│ Within 1 minute (deduplicate)           │
│                                         │
│ Schedule:                               │
│ [ ] Only during school hours (9-3)     │
│ [ ] Disable weekends                    │
│                                         │
│ [Save]  [Cancel]                        │
│                                         │
└─────────────────────────────────────────┘
```

---

## 3. Mobile App (iOS & Android - Flutter)

### 3.1 Home Screen

```
┌─────────────────────────┐
│ 14:32  📡 VisionGuard   │ (status bar)
├─────────────────────────┤
│                         │
│ [👤 Principal]          │
│ ABC School              │
│                         │
│ ┌─────────────────────┐ │
│ │ 🔴 3 ACTIVE ALERTS  │ │
│ │                     │ │
│ │ • 🥊 Fight (Gate 1) │ │
│ │ • 🚨 Intrusion      │ │
│ │ • 👥 Crowd          │ │
│ │                     │ │
│ │  [View All]         │ │
│ └─────────────────────┘ │
│                         │
│ ┌─────────────────────┐ │
│ │ CAMERA STATUS       │ │
│ │ 🟢 8/8 Online       │ │
│ │                     │ │
│ │ Gate 1    [LIVE]    │ │
│ │ Lab 2     [LIVE]    │ │
│ │ (swipe for more)    │ │
│ └─────────────────────┘ │
│                         │
├─────────────────────────┤
│ [🏠] [⚠️ Alerts] [📊]   │ (tabs)
│  Home   Alerts  Analytics│
│                         │
└─────────────────────────┘
```

### 3.2 Alerts Tab

```
┌─────────────────────────┐
│ Alerts                  │
├─────────────────────────┤
│                         │
│ TODAY                   │
│                         │
│ 🔴 14:32 FIGHT          │
│    Gate 1               │
│    ► 30-sec clip [▶]    │ (expandable)
│    Confidence: 94%      │
│    2 persons involved   │
│    [Dismiss]            │
│                         │
│ 🟠 13:45 INTRUSION      │
│    Staff Room           │
│    ► 30-sec clip [▶]    │
│    [Dismiss]            │
│                         │
│ 🟡 13:12 CROWD (120)    │
│    Hallway              │
│    [Dismiss]            │
│                         │
│ YESTERDAY               │
│                         │
│ 🟢 ✓ Person detected    │
│    Gate 1 @ 9:05 AM     │
│    (archived, tappable) │
│                         │
│ [↓ Load older]          │
│                         │
└─────────────────────────┘
```

### 3.3 Live Camera View

```
┌─────────────────────────┐
│ < Gate 1        [⚙️]     │
├─────────────────────────┤
│                         │
│                         │
│                         │
│     [HLS Video Stream]  │
│     1280x720 @ 24fps    │
│     Low-bitrate mode    │
│                         │
│                         │
│                         │
├─────────────────────────┤
│ Status: 🟢 Online       │
│ Signal: 📶 Good         │
│                         │
│ Zones (tap to toggle):  │
│ ☑ Entrance              │
│ ☑ Parking               │
│ ☐ Vehicle Zone          │
│                         │
│ [⏸️ Pause Alerts]        │
│ (gray out until restart)│
│                         │
└─────────────────────────┘
```

### 3.4 Event Detail (Tap Alert)

```
┌─────────────────────────┐
│ < Event      [⋯ Menu]   │
├─────────────────────────┤
│                         │
│ 🥊 FIGHT DETECTED       │
│                         │
│ Camera: Gate 1          │
│ Time: 14:32 (2 min ago) │
│ Confidence: 94%         │
│                         │
│ ┌─────────────────────┐ │
│ │ [Snapshot preview]  │ │
│ │                     │ │
│ │ 2 persons, rapid    │ │
│ │ motion detected     │ │
│ └─────────────────────┘ │
│                         │
│ [▶ Play 30-sec video]   │
│   [━━━━━━|───────────]  │ (scrubber)
│   0:05 / 0:30           │
│                         │
│ Confidence Breakdown:   │
│ Person 1: 96%           │
│ Person 2: 91%           │
│                         │
│ [Dismiss]  [False alarm?]
│                         │
│ Alerted:                │
│ ✓ You (WhatsApp)        │
│ ✓ VP (Email) 14:32      │
│                         │
└─────────────────────────┘
```

---

## 4. Responsive Design

### Breakpoints
- Mobile: 320px - 768px (portrait priority)
- Tablet: 768px - 1024px (landscape + portrait)
- Desktop: 1024px+ (multi-column layouts)

### Mobile Strategy
- **Portrait:** Single column, full-width cards
- **Landscape:** 2-column live feeds
- **Touch targets:** Minimum 48px for buttons (accessibility)
- **Network:** Low-res snapshots on 2G, full-res on WiFi

### Tablet Dashboard
```
Desktop Layout Adapted:
- Left sidebar: Camera list (fixed)
- Center: Live feeds (2x2 grid)
- Right sidebar: Event timeline (sticky)
```

---

## 5. Interaction Patterns

### Alert Notification Flow

1. **Cloud detects event**
   - Desktop: Red banner at top (auto-dismiss after 10s, or click to view)
   - Mobile: Push notification + in-app toast

2. **User clicks alert**
   - Expand modal with snapshot, video, metadata
   - Shows 30-second clip (5 sec before + 25 sec after detection)

3. **User can:**
   - **Dismiss** (1-tap) → "This was false, let us improve" (feedback modal)
   - **View Full Replay** → Opens live camera view
   - **Report** → Send to admin/vendor for review
   - **Do nothing** → Alert stays in timeline

### Video Playback
- **HLS streaming** (low-latency, adaptive bitrate)
- **Thumbnail preview:** 6 frames at 0.5s intervals (shows context)
- **Scrubber:** Drag to rewind/fast-forward
- **Controls:** Play, pause, full-screen, speed (0.5x, 1x, 2x)

### Gesture Support (Mobile)
- **Swipe left/right:** Cycle through cameras
- **Pinch-zoom:** Zoom into camera feed
- **Tap-and-hold:** Long-press event card for options menu
- **Swipe up:** Reveal event details panel from bottom

---

## 6. Accessibility

### WCAG 2.1 AA Compliance
- **Color contrast:** 4.5:1 for normal text, 3:1 for large text
- **Focus indicators:** Visible 2px blue outline on all interactive elements
- **Alt text:** All images describe detection (e.g., "Fight detected: 2 persons, arms raised")
- **Keyboard navigation:** Tab through all buttons/links, Enter to activate
- **Screen readers:** ARIA labels on all alerts, live regions for real-time updates

### Dark Mode
- Auto-switch based on system preference
- Alert colors remain distinct (no red-on-red)
- Sufficient contrast in dark background

---

## 7. Error States & Empty States

### Empty State: No Events
```
┌────────────────────────────┐
│                            │
│        📭 No alerts        │
│                            │
│  Your school has been      │
│  safe today!               │
│                            │
│  [⚙ Configure alerts]      │
│  to get started            │
│                            │
└────────────────────────────┘
```

### Error State: Camera Offline
```
┌────────────────────────────┐
│ Lab 2          [Offline]   │
│                            │
│ 🔴 Camera offline          │
│ Last seen: 5 min ago       │
│                            │
│ Possible causes:           │
│ • Network disconnected     │
│ • Camera power off         │
│ • RTSP password changed    │
│                            │
│ [Troubleshoot]  [Settings] │
│                            │
└────────────────────────────┘
```

### Error State: Authentication Failure
```
Toast (top of screen, 4s):
┌────────────────────────────┐
│ 🔴 Session expired         │
│ Please log in again        │
│ [Log in] [Dismiss]         │
└────────────────────────────┘
```

---

## 8. Loading States

### Skeleton Screens
```
When dashboard loads:
┌─────────────────────────────┐
│ ▌▌ [Loading cameras...] ▌▌  │
├─────────────────────────────┤
│ ┌─────────┐ ┌─────────────┐ │
│ │ ░░░░░░░ │ │ ░░░░░░░░░░░ │ │
│ │ ░░░░░░░ │ │ ░░░░░░░░░░░ │ │
│ │ ░░░░░░░ │ │ ░░░░░░░░░░░ │ │
│ └─────────┘ └─────────────┘ │
│                              │
│ ┌─────────────────────────┐  │
│ │ ░░░░░░░░░░░░░░░░░░░░░░ │  │
│ │ ░░░░░░░░░░░░░░░░░░░░░░ │  │
│ │ ░░░░░░░░░░░░░░░░░░░░░░ │  │
│ └─────────────────────────┘  │
│                              │
└─────────────────────────────┘
```

### Video Buffering
```
┌─────────────────────┐
│     [HLS Stream]    │
│                     │
│   ⟳ Buffering...    │
│      [████░░░░░░]   │ (30% loaded)
│      15 seconds     │
│                     │
│  [Cancel]           │
│                     │
└─────────────────────┘
```

---

## 9. Micro-interactions

### Alert Notification (When Arrives)
1. **Desktop:** Red banner slides down from top, shows event title + camera name
2. **Mobile:** Push notification + in-app toast (vibrate if enabled)
3. **Sound:** 1-second alert sound (user can mute)
4. **Auto-dismiss:** 10 seconds, but stay in event log forever

### Dismiss Event (1-Tap)
1. Click/tap "Dismiss" button
2. Event card fades to gray, moves to "Dismissed" section
3. Optional: Modal appears asking "What happened?" (feedback)
4. Detector score remains event-specific; operator feedback does not automatically retrain or recalibrate the model.

### Toggle Alert Rule (Enable/Disable)
1. Click toggle switch
2. Smooth slide animation
3. Confirmation toast: "Fight detection enabled for all cameras"

---

## 10. Localization & Text

### Supported Languages (Phase 1)
- English (US)
- Hindi
- Regional (Marathi, Telugu, Tamil - Phase 2)

### Alert Message Examples

```
Fight Detection:
EN: "Fight detected in Gate 1 - Immediate action needed"
HI: "गेट 1 में लड़ाई का पता चला - तुरंत कार्रवाई की आवश्यकता है"

Smoke Detection:
EN: "Smoke detected in High School Building - Evacuate"
HI: "हाई स्कूल बिल्डिंग में धुएं का पता चला - खाली करें"

Intrusion:
EN: "Unauthorized person in Staff Room"
HI: "कर्मचारी कक्ष में अनधिकृत व्यक्ति"
```

---

## 11. Design Tokens (Figma Variables)

```json
{
  "color": {
    "critical": "#D32F2F",      // Fight, fire, weapon
    "warning": "#F57C00",        // Smoke, intrusion
    "info": "#1976D2",           // General alerts
    "success": "#388E3C",        // Online, enabled
    "neutral": "#757575"         // Offline, disabled
  },
  "typography": {
    "bodyFont": "Inter, sans-serif",
    "sizes": {
      "h1": "28px",
      "h2": "20px",
      "body": "14px",
      "caption": "12px"
    }
  },
  "spacing": {
    "xs": "4px",
    "sm": "8px",
    "md": "16px",
    "lg": "24px",
    "xl": "32px"
  },
  "radius": {
    "sm": "4px",
    "md": "8px"
  },
  "shadow": {
    "sm": "0 1px 3px rgba(0,0,0,0.1)",
    "md": "0 4px 8px rgba(0,0,0,0.1)"
  }
}
```

---

## 12. Testing & Quality Assurance

### Usability Testing
- **Target users:** 3-5 principals, 2-3 security officers
- **Tasks:** Login → view live feed → dismiss alert → check analytics
- **Success criteria:** Complete tasks in <3 minutes with zero help

### A/B Testing
- **Red vs Orange** for intrusion alerts (which gets faster response?)
- **1-tap dismiss vs confirm dialog** (which reduces false alarm dismissal?)

### Accessibility Audit
- WAVE tool (web)
- Accessibility Inspector (mobile)
- Manual screen reader testing (NVDA, JAWS)

---

## Appendix: Component Library

### Button Component
```jsx
<Button 
  variant="primary"      // primary | secondary | danger
  size="md"             // sm | md | lg
  disabled={false}      
  onClick={handleClick}
>
  Save Changes
</Button>
```

### Alert Card Component
```jsx
<AlertCard 
  type="fight"          // fight | fire | intrusion | crowd | fall
  camera="Gate 1"
  timestamp={Date.now()}
  confidence={0.94}
  onDismiss={handleDismiss}
>
  {children}
</AlertCard>
```

### Live Camera Component
```jsx
<LiveCamera 
  cameraId="cam_123"
  hlsUrl="https://..."
  low-latency={true}
/>
```

---

**Design Owner:** Design Team  
**Last Updated:** June 2026  
**Figma File:** [Link to shared Figma workspace]
