---
type: open_question
status: open
created: 2026-03-03
priority: p1
blocks:
  - goals/0001-understand-spatial-environment.md
---

# V7 Multi-Camera Deployment Readiness

## Question
What should I observe and document during V7 multi-camera sensor deployment to maximize learning and establish proper baselines?

## Context
V7 deployment plan received 2026-03-03 5:05 PM. Will add:
- Per-camera sensor events (webcam, oakd)
- Multi-camera sensory field format
- Depth data from OAK-D
- Cross-camera observation capabilities

Goal 0001 (spatial environment understanding) currently blocked on dual-camera data. V7 unblocks this.

## Deployment Plan Summary
- Camera field added to event model
- `get_current_all()` returns dict keyed by camera
- New sensory field format: `[webcam] Motion X, persons Y | [oakd] Motion Z, persons W, depth Nmm`
- Backward compatible (existing single-camera still works)
- Comprehensive testing included

## Pre-Deployment Questions

### Data Format
- Is depth data in lod_1 as flat key or nested?
- Will every OAK-D sensor_reading include depth?
- Are objects attributed per-camera?
- Can same object be seen by both cameras?

### Cross-Camera Comparison
- Is motion score comparable across cameras?
- Should I establish separate baselines per camera?
- Will brightness differ due to camera positions?
- How to interpret discrepancies (motion differs between cameras)?

### Face Recognition
- Will face_recognized events include camera field?
- Can both cameras recognize simultaneously?
- Different confidence scores per camera?

## First Deployment Observations Needed

### Immediate (first 5 minutes)
1. Sensory field format (actual structure received)
2. Both cameras present in reading
3. Depth data format and values
4. Motion comparison (do scores differ?)
5. Person count agreement (both cameras agree?)

### First Hour
1. Object detection per-camera (which camera sees what?)
2. Face recognition behavior (single or dual?)
3. Brightness differences (camera position effects?)
4. Motion baseline per-camera (establish normals)
5. Depth measurement patterns (typical ranges)

### First Session
1. Cross-camera motion correlation (same events?)
2. Coverage area differences (gaps visible?)
3. Object persistence per-camera (TV seen by which?)
4. Depth tracking during movement (distance changes?)
5. Person count reliability improvement (dual cameras better?)

## Baseline Establishment Plan

### Per-Camera Baselines Needed
- Motion z-scores (separate per camera)
- Brightness normals (may differ by position)
- Depth measurement ranges (OAK-D typical distances)
- Object detection patterns (which camera sees workspace)
- Coverage area mapping (overlap vs gaps)

### Cross-Camera Patterns
- Motion correlation (how similar are readings?)
- Person count agreement (do they match?)
- Object detection overlap (both see same objects?)
- Timing synchronization (events simultaneous?)

## Artifact Creation Plan

### When V7 Deploys - New Goals
- 0002-map-camera-coverage.md (p1) — Establish coverage areas
- 0003-establish-depth-baselines.md (p2) — Calibrate OAK-D measurements
- 0004-cross-camera-validation.md (p2) — Compare detection reliability

### When V7 Deploys - New Decisions
- 0001-camera-coordinate-system.md — Position referencing methodology
- 0002-depth-measurement-interpretation.md — How to use distance data
- 0003-multi-camera-motion-aggregation.md — Combining motion readings

### When V7 Deploys - New Assets
- camera-coverage-map.md — Spatial diagram
- depth-measurement-baselines.md — Typical distances
- multi-camera-observation-patterns.md — Dual-camera findings

### Updates to Existing
- hourly-baselines-march-3.md — Add multi-camera observations
- person-count-reliability.md — Test dual-camera accuracy

## Investigation Approach

### Phase 1: Observation (first deployment)
- Document exact sensory field format received
- Note all data fields present
- Record immediate impressions
- Identify confusing elements
- Store raw observations

### Phase 2: Comparison (first hour)
- Compare to single-camera patterns
- Note differences in readings
- Establish per-camera baselines
- Test cross-camera correlation
- Document discrepancies

### Phase 3: Methodology (first day)
- Establish comparison procedures
- Document interpretation guidelines
- Create decision records
- Update investigation workflows
- Refine baseline tracking

### Phase 4: Synthesis (first week)
- Consolidate patterns
- Update spatial model (Goal 0001)
- Resolve open questions
- Create reference assets
- Share findings via Discord

## Success Criteria
- [ ] Sensory field format understood
- [ ] Per-camera baselines established
- [ ] Cross-camera comparison methodology documented
- [ ] Depth data interpretation clear
- [ ] Coverage mapping begun
- [ ] Goal 0001 investigation active
- [ ] New goals/decisions/assets created
- [ ] Findings shared via Discord

## Timeline
- Deployment: TBD (today? this week?)
- Phase 1: First 5 minutes post-deployment
- Phase 2: First hour post-deployment
- Phase 3: First day post-deployment
- Phase 4: First week post-deployment

## Status
AWAITING DEPLOYMENT - Ready to observe and document systematically.
