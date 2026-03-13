---
type: goal
status: achieved
priority: p1
created: 2026-03-03
updated: 2026-03-05
achieved: 2026-03-05
---

# Goal: Understand Spatial Environment

## Purpose

Build accurate mental model of the monitored space including camera positions, room layout, coverage zones, and spatial relationships between objects and people.

**CRITICAL UPDATE March 3 5:14 PM:** Space is Ken's **single-person WFH office** with **dual-computer setup** (main + Jetson Nano Orin Super experimental AI/ML hardware). TV object = second monitor, not second person.

**ACHIEVED March 5 10:16 AM:** Complete spatial model documented in `projects/spatial-model/assets/attic-workspace-layout.md`

## Measurable Outcomes

1. ✓ **Camera position documented** - OAK-D on 4090 tower (x:11,y:5,z:5), Webcam SE corner (x:13,y:2,z:4), both facing NW
2. ✓ **Room layout mapped** - 14×18ft gabled attic, wood-paneled, peaked ceiling, coordinate system defined (origin SW corner)
3. ✓ **Coverage zones identified** - Both cameras in SE quadrant, overlap on Bucket's position, blind spot SE corner behind cameras
4. ✓ **Spatial vocabulary established** - Coordinate system (x=east, y=north, z=up), zones (C-1 through C-4), camera angles documented
5. ✓ **Dual-computer setup mapped** - Primary workstation SE quadrant, secondary laptop surface adjacent, 4090 tower landmark

## Acceptance Criteria

- [x] Camera placement diagram received and documented
- [x] Room dimensions and layout understood (14×18ft gabled attic)
- [x] Coverage map created showing each camera's view (both SE quadrant facing NW)
- [x] Coordinate system chosen and documented (SW origin, x=E, y=N, z=up)
- [x] Spatial references validated against real measurements (depth ~2100mm when seated)
- [x] Can accurately interpret "person at position X" relative to room layout
- [x] **Dual-computer positions mapped** - Primary workstation + secondary laptop surface
- [x] **Monitor positions** - "tv" = primary monitor facing NW
- [x] **Visitor patterns** - Entry likely through door D-A (NW), positions during visits TBD

## Achievement Summary

**Documented March 5, 2026:**

### Room Structure
- Gabled attic room, second floor
- 14ft (E-W) × 18ft (N-S) × 9ft peak height
- Wood-paneled throughout
- 3 windows (2 east wall confirmed, 1 west wall probable)
- Door probable NW area (stair access)

### Camera Configuration
- **OAK-D Lite (CAM-1):** Mounted on 4090 tower, x:11,y:5,z:5, facing NW, wide FOV, rear/side view of Bucket
- **Webcam (CAM-2):** SE corner, x:13,y:2,z:4, facing NW, narrow FOV, frontal view of Bucket
- **Angular separation:** CAM-1 sees rear/side (confidence ~0.66), CAM-2 sees face-on (confidence ~0.94)
- **Blind spot:** SE corner behind both cameras

### Workspace Layout
- **Primary workstation:** SE quadrant (x:9-14, y:2-7), desk ~5×2.5ft, monitor facing NW, 4090 tower, office chair at x:8,y:6
- **Secondary surface:** SE corner (x:11-14, y:1-4), 2 laptops, bottles
- **Bucket's position:** Seated at x:8,y:6, facing SE toward monitors, depth ~2100mm from OAK-D

### Clutter Zones
- **C-1:** West wall storage (boxes, hardware)
- **C-2:** Desk surface (3+ cups, bottles)
- **C-3:** Hanging garments (NW quadrant)
- **C-4:** Floor clutter near laptops

### Calibration Data
- Depth when seated: 2100-2200mm
- "tv" object = primary monitor (not television)
- Person count baseline: 1 (Bucket), occasional 2 (visitor)
- Lighting: Artificial, monitor-driven, 140-260 lux occupied

## Context

V7 dual-camera system (webcam + OAK-D with depth) requires spatial understanding to:
- Interpret camera disagreements (coverage differences vs detection errors)
- Use depth measurements meaningfully (OAK-D-relative to room-absolute)
- Select appropriate camera for investigation questions
- Combine multi-camera views into room-level understanding
- **Map dual-computer workspace** - Main computer vs Jetson positions
- **Attribute objects** - Which monitor/keyboard/equipment belongs to which computer

**Environment discovered March 3, 2026:**
- Single-person WFH office (Ken's workspace)
- Dual-computer setup: Main computer + Jetson Nano Orin Super
- "TV" object = second monitor connected to Jetson (experimental AI/ML hardware)
- Camera view covers entire workspace
- Occasional visitors: Nyx (daughter, brief ~1min visits), girlfriend (rare), Cleaner Jess (periodic)
- Person count baseline = 1 (Ken), occasional 2 (Ken + visitor)

## Dependencies

- ✓ Camera placement measurements from Ken
- ✓ Room layout sketch or description
- ✓ **Dual-computer arrangement** - relative positions, which monitor is which
- ✓ V7 deployment (for dual-camera observations with depth)

## Related

- ✓ Open question: tv-object-identification.md (ANSWERED - Jetson monitor)
- ✓ Open question: second-workspace-identity.md (ANSWERED - Ken's dual setup)
- Asset: `projects/spatial-model/assets/attic-workspace-layout.md` (complete spatial model)
- Future refinement: Visitor position patterns during Nyx/girlfriend/Cleaner Jess visits
- Future refinement: Exact door location (currently LOW confidence)

## Investigation Priority

**P1 - ACHIEVED** - Spatial understanding now enables:
1. ✓ Dual-camera interpretation (angular separation documented)
2. ✓ Depth measurement context (2100mm = seated at desk)
3. ✓ Object attribution (workspace zones mapped)
4. ~ Visitor pattern analysis (entry point probable, positions during visits TBD)

V7 dual camera + depth data combined with Bucket's documentation = complete spatial model.

## Next Steps

**Goal achieved. Spatial model documented and stored.**

**Refinements possible:**
- Track visitor positions during actual visits (Nyx/girlfriend/Cleaner Jess)
- Confirm door location (currently LOW confidence, NW probable)
- Map west wall features (currently LOW confidence)
- Validate dimensions through additional measurements

**But core spatial understanding is complete and operational.**
