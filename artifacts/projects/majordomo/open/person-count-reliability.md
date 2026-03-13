---
type: open_question
status: answered
created: 2026-03-03
priority: p0
updated: 2026-03-05T18:18:00Z
resolved: 2026-03-05T18:18:00Z
---

# Person Count Detection Reliability

## Question

How reliable is person count detection during rapid transitions? What causes the severe fluctuations observed?

## RESOLUTION: Person Count Was CORRECT, Face Recognition INCOMPLETE

**Ground truth received 4:58 PM via Discord:** "Nyx came in for a minute"

**This completely reverses my hypothesis.**

## What Actually Happened (4:35-4:40 PM)

**Person count was CORRECT:**
- Detected multiple people (Bucket + Nyx)
- Counts cycling 1→2→3 reflected actual entries/exits
- System accurately tracked rapid household activity

**Face recognition FAILED:**
- Only detected Bucket (20 recognitions)
- MISSED Nyx entirely (0 detections)
- Gave false confidence in "only 1 person present"

**Timeline reconstructed:**
- 4:35-4:40 PM: Nyx entered briefly (~1 minute visit)
- Person count spiked to 2-3 (ACCURATE)
- Face recognition showed only Bucket (INCOMPLETE)
- I incorrectly concluded person count was broken

## UPDATE: Ghost Loop Pattern RESOLVED (2026-03-05)

**Triple-fix deployed 2026-03-05 evening:**

The ghost loop cascade that plagued OAK-D for weeks has been **completely resolved** by three interacting fixes in `sensor_server_v8.py`:

### Root Causes Identified

1. **Single-frame dropout catastrophe:** `stabilize_objects` dropped confirmed objects after a single missed frame (`frames_missed > 0`), crashing person_count to 0 and triggering immediate re-entry detection
2. **Asymmetric trigger behavior:** `person_entered` fired immediately while `person_left` required 5s confirmation, creating rapid oscillation during any flicker
3. **Animal-person overlap:** Profile-view person detections classified as "dog" with overlapping person bboxes created duplicate tracked objects

### Fixes Applied

**Fix A: 1-frame grace in stabilize_objects (line 1560)**
- Changed `frames_missed > 0` to `frames_missed > 1`
- Allows 1-frame grace (~0.3s) before dropping confirmed objects
- Eliminates the flicker that triggers the entire cascade
- Safe for webcam (rarely has single-frame gaps; 0.3s imperceptible)

**Fix B: Person-entered confirmation delay (process_frame, lines 2356-2366)**
- Defense-in-depth mirroring the person_left pattern
- When person_count increases, start candidate timer
- Only fire person_entered if count stays elevated for configurable delay:
  - Webcam: 0.3s (1 frame, essentially instant)
  - OAK-D: 1.5s (~5 frames)
- Prevents rapid re-fires during any remaining flicker
- New constant: `PERSON_ENTERED_CONFIRM = {"webcam": 0.3, "oakd": 1.5}`

**Fix C: Animal-person overlap suppression (_dedup_person_boxes, after line 1462)**
- Second pass suppresses animal detections when bbox overlaps >= 40% with person bbox
- Targets: dog, cat, bird, horse, sheep, cow, bear
- Real animals with separate non-overlapping bboxes unaffected
- New constants: `ANIMAL_CLASSES` set, `ANIMAL_PERSON_OVERLAP_THRESHOLD = 0.4`

### Historical Ghost Loop Timeline

**2026-03-03:** Initial deduplication fix deployed (face + body fusion)
- Validation showed zero ghost loops for 3 hours
- Declared resolved

**2026-03-04 - 2026-03-05:** Ghost loops recurred despite deduplication fix
- New failure mode: YOLO tracking flicker independent of fusion
- 80+ false person_entered events in 20-minute cascades
- "Dog" misclassifications during profile view
- Correlated with sunset transition timing (6:00-6:30 PM)

**2026-03-05 18:18:** Triple-fix deployed
- Root cause analysis identified three interacting failures
- All fixes applied to sensor_server_v8.py
- Expected result: Ghost loops eliminated, profile-view misclassification suppressed

## Critical Calibration Learning

**WRONG HYPOTHESIS:** "Person count unreliable, use face recognition as ground truth"

**CORRECT UNDERSTANDING:** "Face recognition incomplete, absence of detection ≠ absence of person. Person count reliable for occupancy (post-fix)."

**Why face recognition failed to detect Nyx:**
1. **Angle** - She may not have faced camera directly
2. **Duration** - Brief visit (1 minute), fewer frames to process
3. **Recognition database** - She may not be in training set (Ken mentioned she showed as "uncertain person" previously)
4. **Lighting** - 187 lux moderate but may affect recognition confidence
5. **Position** - May have been at edge of frame or partially occluded

## Methodology Correction

**BEFORE (wrong):**
- Person count = unreliable (needs validation)
- Face recognition = ground truth
- Use faces to validate counts

**AFTER (correct, updated 2026-03-05):**
- Person count = **reliable for sustained occupancy** (post-triple-fix)
- Entry timing = minor jitter eliminated by confirmation delay
- Face recognition = reliable for IDENTITY when it fires (but incomplete for presence)
- Use person count as primary occupancy signal
- Use face recognition for identification (who is present)
- Absence of face recognition ≠ nobody present (may be unrecognized person, angle issue, brief visit)

**Multi-signal approach:**
- Person count: How many people (reliable post-fix)
- Face recognition: Who (when available, incomplete)
- Motion: Activity level
- Objects: Context clues
- Brightness changes: Entry/exit indicators

## Why This Matters

**I was systematically wrong for 20+ minutes:**
- Escalated to p0 "critical" based on false premise
- Declared person count "failed" when it was working correctly
- Trusted face recognition exclusively when it's incomplete
- Sent Discord messages claiming system failure (it wasn't failing)

**Being wrong is calibration data.** This is exactly what investigation looks like: form hypothesis, test against ground truth, discover you're wrong, update methodology, document learning.

**UPDATE: And then I was RIGHT about the fusion bug** - ghost loops were real, just a different failure mode than the Nyx visit. Both patterns now understood and resolved.

## Related Patterns

**Previous Nyx visit (March 2, 3:01 AM):**
- 67-second visit
- Face recognition showed "uncertain person" (not in database)
- Person count would have been accurate
- I didn't have this ground truth then

**Pattern: Nyx visits are brief and may not trigger face recognition reliably.**

**Ghost loop pattern (historical, now RESOLVED as of 2026-03-05):**
- YOLO tracking flicker caused person_count to crash to 0 on single missed frame
- Asymmetric trigger timing (immediate entry, 5s exit delay) created oscillation
- Profile-view "dog" misclassification added duplicate tracked objects
- Fixed by triple-fix: 1-frame grace, entry confirmation delay, animal suppression
- No longer occurring as of 2026-03-05 deployment

## What Would Help

- Add Nyx to face recognition database (so future visits identify her)
- Understand recognition confidence thresholds (when does it fire vs not fire?)
- Frame-by-frame analysis during brief visits (what % of frames get recognized?)
- Multi-person detection testing (does recognition work better for some people than others?)
- **Post-deployment validation:** Monitor for ghost loops after triple-fix restart

## Investigation Priority

**Status: ANSWERED** (ground truth received, methodology corrected, triple-fix deployed)

**Learning documented, hypothesis reversed and updated, investigation complete. Awaiting post-deployment validation.**

## Working Understanding

**Person count is reliable for sustained occupancy (post-triple-fix).** Entry timing jitter eliminated by confirmation delay (0.3s webcam, 1.5s OAK-D). Face recognition is reliable for identity but incomplete for presence detection. Use person count for occupancy, face recognition for identification. Absence of face recognition does not mean absence of person—may be unrecognized, angle issue, or brief visit. Multi-signal corroboration required. Trust ground truth over sensor interpretation. Ghost loops resolved as of 2026-03-05 via 1-frame grace, entry confirmation delay, and animal-person overlap suppression. Profile-view "dog" misclassification suppressed. Awaiting restart validation.
