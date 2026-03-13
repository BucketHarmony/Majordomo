---
type: asset
created: 2026-03-03
updated: 2026-03-03
---

# Spatial Model - March 3, 2026

Current understanding of monitored space based on ground truth and observations.

## Environment

**Location:** Bucket's work-from-home office, Stockbridge, Michigan

**Space type:** Single-person office with dual-computer setup

**Camera:** Single webcam view (V7 dual-camera deployment pending)

## Workspace Configuration

**Primary workspace:**
- Bucket's main computer
- Typical objects: keyboard, cup, laptop
- Position: Unknown (awaiting V7 depth data)

**Secondary workspace:**
- Jetson Nano Orin Super (experimental AI/ML hardware)
- Connected to second monitor/display
- YOLO detects as "tv" object
- Position: Unknown (awaiting V7 depth data)
- Usage pattern: Mid-session activation, task-specific

## Occupancy Baseline

**Normal state:**
- 1 person (Bucket, "Bucket" in face recognition)
- Working at either/both computer setups
- Person count = 1

**Brief visits:**
- Nyx (daughter): ~1min visits, occasional
- Not consistently recognized by face detection
- Person count = 2 during visits

**Rare visits:**
- Girlfriend: Not yet observed
- Cleaner Jess: Not yet observed
- Person count = 2 (or 3 if Nyx also present)

## Detection Characteristics

**Person count:**
- Reliable for occupancy quantity
- Baseline = 1 (Bucket alone)
- +1 = Brief visitor (Nyx/girlfriend/Jess)

**Face recognition:**
- Bucket: Consistent, high confidence (0.60-0.68)
- Nyx: NOT in database or low confidence (shows as "uncertain person" or not detected)
- Girlfriend: Unknown
- Cleaner Jess: Unknown

**Objects:**
- Keyboard: Workspace equipment, persistent
- Cup: Workspace equipment, intermittent
- Laptop: Workspace equipment, intermittent
- TV (2 detected): Second monitor for Jetson, mid-session activation
- Bottles: Workspace items, occasional

**Motion:**
- Baseline: 0.0-3.0 (settled work)
- Elevated: 3.0-10.0 (movement, transitions)
- Surge: 10.0+ (standing/sitting, significant activity)

**Brightness:**
- Natural light only (no artificial lighting observed)
- Declining through afternoon/evening
- Extreme negative z-scores (-20 to -55) = baseline expects lights, room doesn't use them
- Use absolute lux values (150-250 typical afternoon/evening)

## Spatial Zones (Hypothesis - Awaiting V7)

**Camera coverage:**
- Captures both computer setups
- Center frame: Primary workspace area
- Right side: Secondary workspace (Jetson/TV)
- Lower right: Workspace equipment (keyboard, bottles)

**Depth ranges (Unknown - Awaiting V7):**
- "Nearby" / "few feet away" = working distance
- Exact measurements pending OAK-D deployment

## TV Pattern (Jetson Activation)

**Behavior:**
- Appears mid-session (NOT at entry)
- Delays: 7-52 minutes after session start
- Indicates Bucket switching to Jetson tasks
- Not continuous presence

**Hypothesis:**
- Jetson used for specific AI/ML work
- Task-specific activation
- Not primary work computer

**Observations:**
- March 3, 3:26 PM: 52min delay after 2:34 PM entry
- March 3, 4:58 PM: 7min delay after 4:51 PM return
- March 3, 5:00 PM: Still present during observation

## Calibration History

**March 3, 2026 - Three major corrections:**

1. **Person count reliability (5:09 PM):**
   - Initially: Person count unreliable, face recognition = ground truth
   - Corrected: Person count reliable, face recognition incomplete

2. **Multi-person workspace (5:10 PM):**
   - Initially: Single workspace, TV = Ken's monitor
   - Corrected: Two workspaces, TV = second person's workspace

3. **Dual computer setup (5:14 PM):**
   - Initially: Two people working adjacent
   - Corrected: Bucket's dual-computer setup, single-person office

**Learning:** Start simple, request ground truth early, avoid complex models without evidence.

## V7 Deployment Needs

**Dual camera (webcam + OAK-D):**
- Depth measurements for workspace zones
- Coverage overlap mapping
- Spatial positioning (absolute, not relative)

**Investigation priorities:**
- Map two computer positions
- Establish depth baselines for working distance
- Attribute objects to correct workspace
- Understand camera coverage limits

## Related Artifacts
- Goal 0001: Understand spatial environment
- tv-object-identification.md (answered)
- second-workspace-identity.md (answered)
- v7-deployment-readiness.md (pending)
