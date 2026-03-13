---
type: asset
created: 2026-03-03T20:08:00-05:00
updated: 2026-03-03T20:08:00-05:00
tags: [detection, reliability, thresholds, calibration]
---

# Detection Reliability Thresholds

## Purpose
Document empirically observed thresholds where detection systems become unreliable. Critical for distinguishing real events from sensor artifacts.

## Camera-Specific Thresholds

### OAK-D Lite (CAM-1)
**Person Detection:**
- **Reliable:** >70 lux
- **Marginal:** 60-70 lux (occasional flicker)
- **Unreliable:** <60 lux (ghost loop artifacts)

**Observed failure mode (March 3, 8:06-8:08 PM):**
- Brightness: 58-73 lux
- Person count flickering: 0→1→2→1→0 rapid cycles
- 29 person_entered/left events in 2 minutes
- Webcam showed stable single occupancy during same period
- **Diagnosis:** Low-light detection instability, not real movement

**Cross-validation:** When OAK-D shows chaos but webcam stable, trust webcam.

### Webcam (CAM-2)
**Person Detection:**
- **Reliable:** >135 lux
- **Marginal:** 120-135 lux
- **Unreliable:** <120 lux

**Face Recognition:**
- **Reliable:** >130 lux
- **Marginal:** 100-130 lux
- **Unreliable:** <100 lux

## Object Detection (YOLO)

### Both Cameras
**General reliability:**
- Large objects (person, tv/monitor): Reliable >100 lux
- Medium objects (laptop, cup): Reliable >120 lux
- Small objects (cell phone, mouse): Unreliable at any brightness (high false positive/negative rate)

**Occlusion effects:**
- Chair disappears when person seated (normal)
- Laptop detection intermittent (viewing angle dependent)
- Cup detection varies with position/lighting

## Cross-Camera Validation Rules

**When cameras disagree:**
1. **Person count:** Trust webcam over OAK-D in low light (<70 lux OAK-D)
2. **Face recognition:** Webcam only (OAK-D doesn't have face recognition)
3. **Motion:** Compare both - if one shows spike and other doesn't, verify with person count
4. **Objects:** YOLO detections are hints, not ground truth - expect intermittent detection

**Ghost loop detection:**
- **Artifact:** One camera shows rapid person_entered/left, other stable
- **Real:** Both cameras show person_entered/left in sync
- **Example artifact:** March 3, 8:06-8:08 PM (OAK-D chaos, webcam stable)
- **Example real:** March 2, 10:31-10:43 AM (both cameras showed rapid entries during work crisis)

## Lighting Transition Zones

**Twilight (sunset ±30 min):**
- Rapid brightness changes
- Detection instability as cameras cross thresholds
- Expect increased false positives/negatives
- **Mitigation:** Require sustained detection (5s rule) before triggering

**Artificial lighting activation:**
- Sudden brightness jump (e.g., 131→181 lux)
- Brief detection disruption during transition
- Stabilizes within 2-3 seconds

## Depth Sensing (OAK-D Only)

**Position accuracy:**
- **Reliable:** Well-lit scenes, person in center frame
- **Degraded:** Low light, person at frame edges
- **Unreliable:** <50 lux

**Not yet fully characterized - needs more observation.**

## Investigation Methodology

**When encountering detection anomaly:**
1. Check brightness levels (both cameras)
2. Compare against thresholds above
3. Cross-validate with other camera
4. Check for lighting transition timing
5. Require sustained detection before concluding real event
6. Document new failure modes as discovered

## Known Unknowns

- OAK-D depth sensing reliability curve
- Motion detection thresholds (different from person detection)
- Object detection reliability by object class
- Temperature effects on detection (if any)
- Camera warm-up effects after system restart

## Update Log

- **2026-03-03 20:08:** Initial creation. OAK-D person detection threshold established (<70 lux unreliable). Ghost loop artifact pattern documented.
