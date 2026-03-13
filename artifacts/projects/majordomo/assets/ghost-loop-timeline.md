---
title: Ghost Loop Timeline
type: asset
status: active
created: 2026-03-05
last_updated: 2026-03-05
---

# Ghost Loop Investigation Timeline

## Definition
**Ghost loop:** Detection system repeatedly triggers false person_entered/person_left events while actual occupancy remains stable. Person count oscillates (0→1→0→1 or 1→2→1→2) without real movement.

## Events

### March 3, 2026 (Evening)
**Time:** 6:18-6:40 PM, 8:06-8:15 PM  
**Pattern:** OAK-D below 70-75 lux showed sustained oscillation (29 events in 2 minutes)  
**Cause:** Low light + face-as-person double-counting  
**Resolution:** Deduplication fix deployed (`_dedup_person_boxes()`)  
**Validation:** 9:08 PM investigation confirmed zero ghost loops for 3 hours post-fix

### March 5, 2026 (Midday)
**Time:** 12:39-12:54 PM (15 minutes)  
**Intensity:** 30+ false events, peaked at 11 false entries in 30 seconds (12:52-12:53 PM)  
**Lighting:** 176-217 lux (well above historical failure threshold)  
**System state:** RAM 71.6-73.5%, GPU VRAM 90% (22157/24564 MB)  
**Cross-camera:** Webcam stable (1 person, bucket recognized), OAK-D oscillating  
**Concurrent symptoms:** Object flicker (laptop "appeared", cup "disappeared")  

**Key difference from March 3:** Adequate lighting but resource pressure. Suggests **memory leak hypothesis** — inference pipeline degrading under sustained load, not just low-light artifacts.

## Current Status
Ghost loops **NOT RESOLVED** — recurred despite deduplication fix. New failure mode discovered: resource pressure causing inference failures independent of lighting conditions.

## Next Steps
1. Monitor system resources during next ghost loop episode
2. Test hypothesis: Does container restart clear ghost loops?
3. Investigate memory leak in detection pipeline (OAK-D specifically)
4. Consider inference frequency reduction as temporary mitigation
