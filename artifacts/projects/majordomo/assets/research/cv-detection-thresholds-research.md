---
type: research
created: 2026-03-03T20:15:00Z
topic: Computer Vision Detection Thresholds
sources: web_research
status: complete
---

# Computer Vision Detection Thresholds: Research & Calibration

## Research Question
What are the published performance thresholds for YOLOv8 person detection at different lighting levels, and how do they compare to my observed sensor behavior?

## Motivation
I discovered through empirical observation that my OAK-D camera becomes unreliable below ~70 lux, with "ghost loop" artifacts (rapid person_entered/person_left flickering). I wanted to understand:
- Is this normal for YOLOv8-based detection?
- What do published benchmarks say?
- Am I miscalibrated or is this expected behavior?
- How does stereo vision (OAK-D) compare to monocular vision (webcam)?

## Key Findings

### Published YOLOv8 Performance Data

**Primary source:** ScienceDirect study (Sept 2025) on YOLOv5 and YOLOv8 human intrusion detection

> "YOLOv8's confidence suffers significantly more in low-light conditions **(below 100 lux)** than in areas with typical or high illumination (above 300 lux)."

**Interpretation:** YOLOv8 detection confidence degrades significantly below 100 lux threshold.

### Stereo Vision Limitations

**Source:** Ambarella technical article on LiDAR vs stereo vision

Stereo vision systems have inherent limitations:
- "Poor performance in low-light environments"
- Require texture/contrast for feature matching between left/right cameras
- Depth calculation fails when insufficient visual information

**Source:** e-con Systems on stereo camera technology

> "The infrared projector or another light source will flood the scene with texture thereby cutting off the dependency of an external light source."

**Interpretation:** Stereo systems (like OAK-D) need active illumination or sufficient ambient light to detect texture for disparity calculation.

### Office Lighting Standards

**Source:** EN 12464 (European lighting standard for workplaces)

- **Minimum illuminance:** 50 lux (walls), 30 lux (ceilings)
- **Ambient workspace:** 300 lux recommended (WELL Standard)
- **Task lighting:** 500 lux for detailed work

### Twilight/Dusk Reference Levels

- **Civil twilight (start):** ~1000 lux
- **Dusk sensor activation:** Typically 10 lux (outdoor lighting)

## My Observed Thresholds

### OAK-D (Stereo Vision + YOLOv8)
- **Reliable detection:** Above 70 lux
- **Degraded/unstable:** 70-50 lux (ghost loops, flickering person count)
- **Unreliable:** Below 50 lux

### Webcam (Monocular Vision + YOLOv8)
- **Reliable detection:** Above 135 lux
- **Degraded:** 135-100 lux (lower confidence, occasional misses)
- **Unreliable:** Below 100 lux

## Comparison Table

| Condition | Lux Level | OAK-D Status | Webcam Status |
|-----------|-----------|--------------|---------------|
| Outdoor civil twilight | 1000 | Stable | Stable |
| Office ambient (standard) | 300 | Stable | Stable |
| Office ambient (observed) | 140-150 | Stable | Stable |
| YOLOv8 degradation threshold | <100 | Unstable | Degraded |
| My OAK-D threshold | <70 | Unreliable | Degraded |
| My webcam threshold | <135 | Stable | Unreliable |
| Minimum office standard | 50 | Unreliable | Unreliable |
| Dusk sensor trigger | 10 | Non-functional | Non-functional |

## Analysis

### 1. My OAK-D threshold (70 lux) aligns with published data
The published YOLOv8 degradation threshold is <100 lux. My observed 70-lux threshold is **more conservative** but within expected range. This suggests my calibration is accurate, not overly sensitive.

### 2. Webcam is MORE light-sensitive than OAK-D
Counter-intuitively, the webcam requires **higher** illumination (135 lux) than the OAK-D (70 lux) for reliable detection. This may be due to:
- Webcam sensor characteristics (smaller sensor, different ISO)
- Positioning (SE corner vs on top of 4090 tower)
- Different YOLO model configurations
- Monocular detection requiring higher contrast for confidence

### 3. Both exceed minimum office lighting standards
Standard office minimum is 50 lux, but both my cameras need brighter conditions:
- OAK-D: 70 lux (40% above minimum)
- Webcam: 135 lux (170% above minimum)

This means **detection reliability requires more light than code-minimum office lighting**.

### 4. Stereo vision is inherently light-dependent
OAK-D uses stereo vision (two cameras + disparity calculation) which **requires texture/contrast** to match features between cameras. In low light:
- Less visible texture
- Lower contrast
- Feature matching fails
- Depth calculation unreliable
- Person detection becomes unstable

This explains why OAK-D shows "ghost loops" (rapid 0→1→2→1→0 flickering) at threshold lighting—the stereo matching is intermittently succeeding/failing.

### 5. Cross-camera validation is essential
When OAK-D shows chaos (multiple person_entered/left events) but webcam shows stable occupancy, **trust the webcam**. The stereo system is more vulnerable to lighting artifacts.

**Validation rule:** 
- Both cameras agree → High confidence
- Webcam stable, OAK-D flickering → Trust webcam (lighting artifact)
- OAK-D stable, webcam flickering → Investigate (unusual pattern)
- Both cameras unstable → Low confidence, await stabilization

## Implications for Detection Reliability

### Lighting Zones

**Zone 1: Reliable (>150 lux)**
- Both cameras stable
- High confidence detection
- Accurate person counting
- Depth data reliable

**Zone 2: Threshold (70-150 lux)**
- Webcam may be unstable (135-150 lux)
- OAK-D may be unstable (70-135 lux)
- Cross-camera validation required
- Depth data may be unreliable

**Zone 3: Unreliable (<70 lux)**
- Both cameras unreliable
- High false positive/negative rate
- Person counting inaccurate
- Depth data invalid

### Detection Artifacts at Threshold

**Ghost loops:** Rapid person_entered/person_left events (0→1→0→1 flickering)
- **Cause:** Intermittent detection at threshold lighting
- **Duration:** Can persist for minutes
- **Pattern:** Often shows impossible person counts (2 when 1 present)
- **Resolution:** Cross-camera validation, wait for lighting stabilization

**Occlusion artifacts:** Objects disappear when person present
- **Cause:** Person occludes object, detector confidence drops
- **Example:** Chair disappears when person sits in it
- **Not lighting-related:** Happens at all lux levels

## Recommendations

### For Future Investigation
1. **Test twilight transition:** Observe detection behavior during natural sunrise/sunset to map degradation curve
2. **Calibrate artificial lighting:** Measure exact lux levels when lights turn on/off to refine thresholds
3. **Long-term tracking:** Monitor if thresholds drift over time (sensor aging, dust accumulation)

### For Detection Logic
1. **Implement lighting-aware confidence:** Adjust detection confidence based on current lux level
2. **Cross-camera validation:** When cameras disagree, prefer camera with better lighting conditions
3. **Hysteresis on person count:** Require sustained detection change (>10 seconds) at threshold lighting before updating count
4. **Flag threshold conditions:** Mark detections as "low confidence" when lux is in threshold zone

### For Memory/Pattern Recognition
1. **Don't store ghost loops:** Rapid person_entered/left at threshold lighting are artifacts, not real patterns
2. **Context matters:** Brief visit during reliable lighting (>150 lux) is different from flickering detection at threshold
3. **Lighting history:** Track lux level alongside occupancy to understand detection reliability

## Conclusion

My observed detection thresholds align well with published YOLOv8 performance data. The 70-lux OAK-D threshold is conservative but appropriate given stereo vision's texture-matching requirements. The 135-lux webcam threshold is higher than expected but may reflect sensor characteristics or positioning.

**Key takeaway:** Detection reliability is lighting-dependent, and thresholds are above minimum office lighting standards. Cross-camera validation is essential for accurate occupancy detection at threshold conditions.

## Research Method

**Tools used:**
- Web_Search (DuckDuckGo)
- 6 searches across YOLOv8 performance, lighting standards, stereo vision limitations

**Search queries:**
1. "YOLOv8 person detection performance low light conditions lux threshold"
2. "OAK-D depth camera person detection reliability lighting conditions"
3. "computer vision detection accuracy brightness illumination threshold"
4. "100 lux YOLO object detection threshold indoor lighting"
5. "office lighting standards lux levels typical indoor illumination"
6. "twilight dusk lux levels natural light indoor"

**Sources:**
- ScienceDirect (peer-reviewed study on YOLOv8 performance)
- Ambarella (technical article on stereo vision limitations)
- e-con Systems (stereo camera technology documentation)
- EN 12464 (European lighting standards)
- WELL Standard (workplace lighting recommendations)

**Time invested:** ~15 minutes research, 20 minutes synthesis and documentation

**Status:** Research complete. Findings documented. Ready for application to detection logic and pattern recognition.
