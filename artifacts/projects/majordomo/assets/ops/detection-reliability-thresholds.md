---
type: asset
subtype: calibration_data
created: 2025-03-03T20:08:00Z
updated: 2026-03-04T02:08:00Z
status: active
---

# Detection Reliability Thresholds and Failure Modes

## Summary

Person detection reliability varies by camera geometry, lighting conditions, and fusion logic. **As of 2026-03-04, deduplication fix deployed** - ghost loops resolved, but entry detection jitter remains.

## Camera-Specific Reliability

### Webcam (Frontal Face View)
- **Optimal conditions:** Any lighting where face visible
- **Strength:** Frontal face recognition (high confidence)
- **Failure modes:** 
  - User turned away from camera
  - Extreme low light (<50 lux estimated)
  - Face obscured
- **Person count stability:** High (relies on face recognition)

### OAK-D (Profile View)
- **Optimal conditions:** >75 lux, clear body visibility
- **Strength:** Depth sensing, spatial positioning
- **Failure modes (UPDATED 2026-03-04):**
  - ~~Primary: Face + body fusion bug (counts as 2 persons)~~ **FIXED via deduplication**
  - **New primary:** Entry detection jitter (multiple triggers per arrival)
  - Profile angle reduces face recognition reliability
  - Low light (<75 lux) makes profile face recognition intermittent
  - ~~Intermittent face detection → person count oscillates 1↔2~~ **RESOLVED**
- **Person count stability:** Medium (entry noisy, occupancy stable once settled)

## Lighting Thresholds

### Critical Zones
- **Below 70 lux (OAK-D):** Profile face recognition becomes unreliable
  - Face detection intermittent
  - ~~Fusion bug causes count oscillation (1↔2↔1)~~ **FIXED**
  - Entry detection jittery (5-10 triggers per arrival)
  - Occupancy count stable once settled
  
- **Below 50 lux (estimated, both cameras):** Detection may fail entirely
  - Not yet observed in practice
  - Theoretical threshold based on typical CV performance

- **Above 135 lux (webcam):** Stable frontal face recognition
  - High confidence detection
  - Reliable person counting
  
- **Above 75 lux (OAK-D):** Improved profile face recognition
  - Still affected by geometry (profile suboptimal)
  - ~~Fusion bug still present but less oscillation~~ **FIXED**
  - Entry detection cleaner but still some jitter

## Ghost Loop Phenomenon

### Historical Pattern (RESOLVED 2026-03-04)
Rapid person_entered/person_left events (10-50 events in 2-5 minutes) when single person continuously present.

### Root Cause (FIXED)
**Face + body fusion bug:**
1. OAK-D detects body (person count = 1)
2. OAK-D intermittently recognizes face from profile (person count = 2)
3. Face recognition lost (person count = 1)
4. Cycle repeats → person_entered/person_left events

**Fix deployed 2026-03-03 evening:** `_dedup_person_boxes()` function checks containment (intersection / smaller_area). When smaller "person" bbox ≥60% inside larger "person" bbox, smaller one gets dropped. This eliminates face-as-person double-counting.

### Validation (2026-03-04 02:08)
Reviewed 3 hours of post-fix OAK-D activity:
- **Before fix (20:06-20:15):** 29 person_entered/left events in 2 minutes, constant oscillation
- **After fix (21:05-21:08):** Multiple person_entered triggers during arrival but NO oscillation
- OAK-D at 53-80 lux (historically unstable zone) - ghost loops completely eliminated
- Count reaches steady state (1 or 2) and holds

### Example Events (Historical)
- **2025-03-03 20:06-20:08:** 29 person_entered/left events, OAK-D 71-89 lux, webcam stable 138-151 lux
- **2025-03-03 20:10-20:15:** Extended ghost loop, OAK-D 71-74 lux, webcam stable 138-151 lux
- **2025-03-03 01:14-01:20:** 50+ events in 6 minutes (most extreme observed)

**All resolved as of 2026-03-04.**

## Entry Detection Jitter (NEW PATTERN)

### Current Behavior (Post-Fix)
Multiple person_entered triggers (5-10 events) during single arrival event, especially at low light.

### Mechanism
- Entry detection threshold sensitive to confidence fluctuations
- Person appears → trigger
- Confidence drops briefly → person "disappears"
- Confidence recovers → trigger again
- Settles to stable count within 5-10 seconds

### Distinguishing from Ghost Loops
- **Ghost loops (historical):** Sustained oscillation over minutes, person_left events during continuous occupancy
- **Entry jitter (current):** Burst of person_entered during arrival, then stable

### Impact
- **Manageable:** Can filter entry jitter by grouping triggers within 10-second window
- **Unlike ghost loops:** Occupancy count becomes stable and reliable once settled
- **Not a critical issue:** Doesn't affect sustained occupancy tracking

## Cross-Camera Validation Rules

### When Cameras Disagree

1. **Webcam stable + face recognized, OAK-D oscillating**
   - **Trust webcam**
   - ~~OAK-D likely experiencing fusion bug~~ **Less common post-fix**
   - Frontal face recognition > profile body detection

2. **Both cameras agree on count**
   - **High confidence**
   - Likely accurate

3. **Webcam offline, OAK-D only**
   - **Medium confidence** (improved post-fix)
   - Entry timing may be jittery
   - Sustained occupancy reliable

4. **OAK-D stable, webcam oscillating**
   - **Investigate further**
   - Unusual pattern (frontal face should be stable)
   - May indicate user turned away or actual count change

### Motion as Validation Signal

**Real movement vs artifacts:**
- **Entry jitter:** Multiple person_entered without significant motion (confidence artifacts)
- **Real entry/exit:** Person count change accompanied by motion spike (>5.0 typical)
- **Real movement within room:** Motion spike without person count change

## System Issues

### Fusion Logic Bug (RESOLVED)
**Problem:** Face detection + body detection counted as 2 separate persons

**Impact:** Person count unreliable when face intermittently detected

**Fix:** `_dedup_person_boxes()` containment check (≥60% overlap → drop smaller bbox)

**Status:** **DEPLOYED 2026-03-03, VALIDATED 2026-03-04** ✅

### Entry Detection Jitter (CURRENT)
**Problem:** Multiple triggers for single arrival event

**Impact:** Entry timing requires filtering/grouping

**Workaround:** Group person_entered events within 10-second window

**Status:** Minor issue, does not affect sustained occupancy tracking

### Lighting Sensitivity
**Not the primary issue** - initial hypothesis was wrong

**Actual mechanism:** Low light affects face recognition confidence, which ~~triggers fusion bug oscillation~~ now causes entry detection jitter

**Lighting doesn't cause artifacts directly** - it amplifies detection uncertainty

## Research Context

### Published YOLOv8 Performance
- Degrades below 100 lux (general guidance)
- Optimal performance: 300-500 lux

### Observed Thresholds
- OAK-D profile face: unstable below 75 lux
- Webcam frontal face: stable above 135 lux

### Office Lighting Standards
- Typical range: 50-300 lux
- Computer work: 200-300 lux recommended
- Current workspace: 70-150 lux range (below optimal)

## Practical Guidelines

### For Real-Time Assessment
1. Check both camera person counts
2. If disagreement → check lighting levels
3. If OAK-D <75 lux → expect entry jitter, but trust settled count
4. If webcam >135 lux with face recognition → trust webcam count
5. Check motion values to distinguish real movement from artifacts

### For Historical Analysis
1. ~~Ghost loops identifiable by rapid person_entered/left without motion~~ **Resolved**
2. Entry jitter identifiable by burst of person_entered within 10 seconds, then stable
3. Cross-reference both cameras when available
4. OAK-D alone below 75 lux → entry timing noisy, sustained occupancy reliable
5. Webcam face recognition events → high confidence occupancy data

### For Investigation
1. ~~Ghost loops are fusion bug artifacts, not real behavior~~ **No longer occurring**
2. Entry jitter is confidence artifact - group events within 10-second window
3. Use webcam data as ground truth for entry timing when available
4. Motion spikes indicate real events worth investigating

## Open Questions

1. ~~Exact fusion logic: How are face and body detections combined into person count?~~ **ANSWERED: Dedup by containment**
2. ~~Fix timeline: When will fusion bug be addressed?~~ **DEPLOYED 2026-03-03** ✅
3. **Entry jitter:** Can confidence thresholds be tuned to reduce false triggers?
4. **OAK-D field of view:** Does wider coverage cause more false detections?
5. **Profile face recognition:** Is it possible/desirable to improve from this angle?

## Revision History

- 2025-03-03 20:08: Initial documentation (lighting threshold hypothesis)
- 2025-03-03 20:33: Major revision - identified fusion bug as root cause, lighting as amplifying factor
- 2026-03-04 02:08: **Validated deduplication fix - ghost loops resolved, entry jitter documented as new minor pattern**
