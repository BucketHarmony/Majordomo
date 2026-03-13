---
type: open_question
status: answered
created: 2026-03-03
priority: p1
answered: 2026-03-03
---

# Second Workspace Identity

## Question
Who uses the second workspace visible in camera frame? TV object appears mid-session - is this a second person's arrival or Ken's equipment?

## Answer (2026-03-03 5:14 PM)
**Ken's own second computer setup.** Not a second person.

Ground truth from Ken:
- "This is my work from home office"
- "Second computer with Jetson Nano Orin Super from previous experiments"
- "Nobody but me and Nyx are ever in here, occasionally girlfriend and perhaps Cleaner Jess"

## Corrected Spatial Model

**Workspace:**
- Single-person office (Ken's WFH space)
- Two-computer setup: main computer + Jetson Nano Orin Super (experimental AI/ML hardware)
- Camera view captures both computer positions
- TV object = second monitor/display connected to Jetson

**Occupancy baseline:**
- Normal: 1 person (Ken working alone)
- Brief visits: Nyx (daughter, ~1min visits, occasional)
- Rare visits: Girlfriend, Cleaner Jess (not yet observed)

**TV pattern reinterpreted:**
- TV appearing mid-session = Ken activating second computer (Jetson)
- NOT second person arriving
- IS Ken's task-switching behavior
- Hypothesis: Jetson used for specific AI/ML tasks, not continuous work

## Calibration Learning

**Initial hypothesis (WRONG):**
- Two separate workspaces
- TV = second person's monitor
- Multi-person simultaneous work environment
- Person count 2-3 = multiple workers

**Corrected understanding (RIGHT):**
- Single person, dual-computer setup
- TV = Ken's experimental Jetson hardware
- Brief household visitors (Nyx, girlfriend, Jess)
- Person count 2 = Ken + brief visitor

## Investigation Impact

**Simplifies:**
- Occupancy analysis (baseline = 1 person)
- Session tracking (all sessions = Ken's)
- Object attribution (all workspace objects = Ken's)

**Still requires:**
- Spatial mapping (two computer positions, camera coverage)
- Depth data (V7) for workspace zone separation
- Face recognition for visitor identification (Nyx/girlfriend/Jess)

## Related
- tv-object-identification.md (answered: second monitor for Jetson)
- Goal 0001 (spatial environment understanding)
- person-count-reliability.md (answered: person count reliable)
