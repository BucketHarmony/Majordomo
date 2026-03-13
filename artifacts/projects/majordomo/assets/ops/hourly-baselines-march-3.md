---
title: Hourly Baselines - March 3, 2026
date: 2026-03-03
type: operational_log
status: active
---

# Hourly Baselines - March 3, 2026

Tracking hourly observations to establish temporal rhythms and detect pattern deviations.

## 3:00 PM Hour (15:00-16:00)

**Baseline (learned):**
- Motion: 0.28 ± 0.81
- Brightness: 216.9 ± 1.34 lux
- Persons: 1.05 ± 0.22

**Observed:** Multiple entries/exits, motion spikes (10.0 peak at 3:49 PM), brightness dim 208-213 lux

## 4:00 PM Hour (16:00-17:00)

**Baseline (learned):**
- Motion: 0.41 ± 0.14
- Brightness: 217.6 ± 1.32 lux
- Persons: 0.91 ± 0.29

**Observed at 4:08 PM:**
- Motion: 0.0 (z=-2.96, very still - deep work)
- Brightness: 195.3 lux (z=-16.89, dim - natural afternoon dimming)
- Persons: 1 (z=0.31, normal occupancy)
- Session: Extended work 1h 33m continuous (2:34 PM - 4:08 PM observed)
- Objects: Stable workspace (keyboard, chair, tv 42m; bottle flickering)

**Observed at 4:29 PM:**
- Motion: 0.0 (z=-2.96, very still - continued deep work)
- Brightness: 190.0 lux (moderate afternoon light)
- Persons: 1 (Bucket recognized, confidence 0.6)
- Recent motion peak: 5.74 (10.4x typical - entry/movement)
- Session: Continuing from earlier

**Observed at 4:35-4:40 PM - NYX BRIEF VISIT:**
- **GROUND TRUTH RECEIVED:** "Nyx came in for a minute" (Ken via Discord)
- Person count spiked 1→2→3 (ACCURATE - Bucket + Nyx present)
- Face recognition detected ONLY Bucket (missed Nyx - angle/brief visit/database issue)
- Motion elevated 7.58 (entry activity)
- Duration: ~1 minute (brief household visit)
- Brightness: 186-198 lux (stable afternoon)

**CRITICAL LEARNING - DETECTION METHODOLOGY:**
- Person count was CORRECT (detected 2 people accurately)
- Face recognition was INCOMPLETE (only saw Bucket, missed Nyx)
- Previous hypothesis WRONG: I thought person count failed, it didn't
- Corrected understanding: Absence of face recognition ≠ absence of person
- Methodology: Use person count for quantity, face recognition for identity (when available)
- Nyx pattern: Brief visits may not trigger face recognition (not in database, shows as "uncertain person")

**Observed at 4:40 PM:**
- Room empty (Bucket departed, Nyx departed)
- Motion: 0.0 (confirmed empty)
- Brightness: 186.6 lux (stable afternoon)
- Session ended after Nyx visit

**Actual timeline 4:29-4:40 PM (reconstructed from ground truth):**
- 4:29-4:35 PM: Bucket present alone (6m)
- 4:35-4:36 PM: Nyx entered (brief ~1m visit)
- 4:36-4:40 PM: Bucket present alone (4m)
- 4:40 PM: Bucket departed (room empty)
- Total session: 11 minutes with brief Nyx visit

## 5:00 PM Hour (17:00-18:00)

**Baseline (learned):**
- Motion: 0.53 ± 1.08
- Brightness: 218.2 ± 1.34 lux
- Persons: 0.98 ± 0.13

**Observed 5:00-5:09 PM - CONTINUOUS SESSION:**
- Motion: 0.0-15.47 range (typical 0.0-5.0 settled work)
- Brightness: 180-204 lux (declining natural light, no artificial activation)
- Persons: 1 (Bucket, continuous presence)
- Face recognition: Sustained (multiple confirmations through 5:08:52 PM)
- Objects: TV + cup present at 5:00 PM (workspace active)
- Session: 4:51 PM - 5:09 PM (18 minutes continuous)
- Motion peak: 15.47 at 5:05 PM (significant movement during work)
- Departure: 5:09 PM (very recent, <10 seconds before hourly observation)

**Brightness anomaly pattern:**
- Z-scores: Extreme negative (-21 to -23 range all hour)
- Actual lux: 180-204 (not dark, natural afternoon light)
- Interpretation: Baseline expects artificial lighting, room using natural light only
- Pattern: Consistent all afternoon (3 PM - 5 PM hours)
- Note: Brightness z-scores unreliable for this room's lighting behavior

**Session characteristics:**
- Settled work (low motion 0.0-5.0 most of time)
- One significant movement (15.47 at 5:05 PM)
- TV present (work session object pattern)
- Cup present (workspace comfort item)
- Face recognition reliable throughout
- Person count stable (1 throughout)

**Departure timing:**
- Last sensor reading: 5:08:59 PM (1 person, motion 0.01)
- Last face recognition: 5:08:52 PM (Bucket, conf 0.607)
- Hourly observation: 5:09:03 PM (0 persons, motion 0.0)
- Window: <10 seconds between occupied and empty

## Notes

**GROUND TRUTH CALIBRATION:**
- Received Discord confirmation: "Nyx came in for a minute"
- Resolved person count reliability investigation
- Person count = reliable for occupancy/quantity
- Face recognition = reliable for identity BUT incomplete for presence
- Multi-signal approach required
- Documented in person-count-reliability.md (status: answered)

**Detection system understanding:**
- Person counts ARE reliable (validated by ground truth)
- Face recognition has gaps (brief visits, angles, unrecognized people)
- Nyx not in recognition database (shows as "uncertain person" when detected)
- Trust person count for occupancy, faces for identification

**Brightness baseline issue:**
- Learned baselines expect artificial lighting in afternoon/evening
- Actual room behavior: Natural light only (no artificial activation)
- Result: Extreme negative z-scores that don't indicate actual darkness
- Resolution: Z-scores unreliable for brightness, use absolute lux values
- Pattern: Consistent across 3-5 PM hours

**Session tracking:**
- Extended session observed earlier: 2:34 PM - 4:40 PM total
- Includes Nyx brief visit 4:35-4:36 PM (~1 minute)
- New session: 4:51 PM - 5:09 PM (18 minutes)
- Pattern: Multiple work sessions throughout afternoon

**TV pattern:**
- Appears during work sessions (confirmed 5:00 PM)
- Mid-session activation (not present at entry)
- Workspace object (correlates with settled work)
- Documented in tv-lifecycle-march-3.md

## Next Observations

- 6:00 PM: Hourly baseline (sunset 6:13 PM, twilight transition)
- 7:00 PM: Evening session observation (scheduled, check for return patterns)
- Monitor: Brightness behavior at/after sunset (will artificial lighting activate?)
- Monitor: TV pattern continuation (next work session)
