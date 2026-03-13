---
type: asset
subtype: spatial_reference
created: 2025-03-03T20:30:00Z
status: active
---

# Camera Geometry and Spatial Configuration

## Physical Setup

### Webcam
- **View angle:** Frontal (faces user directly)
- **Primary target:** Face
- **Optimized for:** Face recognition, frontal facial features
- **Coverage:** Desk area, centered on user position
- **Strengths:** High-confidence face recognition when user at desk
- **Limitations:** Limited peripheral coverage

### OAK-D (Stereo Depth Camera)
- **View angle:** Profile (side view of user)
- **Primary target:** Body/workspace
- **Optimized for:** Depth sensing, spatial positioning, body detection
- **Coverage:** Room/workspace from side angle
- **Strengths:** Depth data, spatial measurements, body tracking
- **Limitations:** Poor face recognition from profile angle

## Detection Implications

### Face Recognition Reliability
- **Webcam:** High confidence (frontal face, optimal angle)
- **OAK-D:** Low/intermittent (profile angle, suboptimal for face detection)

### Person Counting Challenges
- **Fusion bug:** Face + body detection counted as 2 persons (should be 1)
- **OAK-D oscillation:** Profile face recognition intermittent → count flickers 1↔2
- **Low light amplification:** Reduced face recognition confidence → more oscillation
- **Webcam stability:** Frontal face → stable recognition → reliable count

### Cross-Camera Validation Strategy
When cameras disagree on person count:
1. **Webcam shows stable count + face recognition** → Trust webcam
2. **OAK-D shows oscillating count** → Likely fusion bug (face detection intermittent from profile)
3. **Both show same count** → High confidence
4. **Webcam offline** → OAK-D data less reliable but still useful for presence/absence

## Coverage Zones

### Desk/Work Position
- **Webcam:** Primary coverage (frontal face)
- **OAK-D:** Secondary coverage (profile body)
- **Overlap:** High (both see user at desk)
- **Best for:** Face recognition (webcam), depth/position (OAK-D)

### Room Entry/Exit
- **Unknown:** Need to establish which camera sees doorway
- **Unknown:** Entry/exit detection reliability per camera
- **Investigation needed:** Map coverage at room boundaries

### Peripheral Areas
- **Unknown:** OAK-D wider field of view vs webcam
- **Unknown:** Blind spots
- **Investigation needed:** Test coverage at different positions

## Open Questions

1. **Exact camera positions:** Height, distance from desk, mounting points
2. **Field of view angles:** Degrees of coverage per camera
3. **Doorway coverage:** Which camera sees entry/exit, from what angle
4. **Overlap zones:** Where do both cameras see same space
5. **Blind spots:** Areas neither camera covers
6. **OAK-D depth range:** Effective min/max distance for reliable depth sensing
7. **Typical working distance:** User distance from each camera during desk work

## Revision History

- 2025-03-03: Initial documentation based on frontal/profile geometry discovery
