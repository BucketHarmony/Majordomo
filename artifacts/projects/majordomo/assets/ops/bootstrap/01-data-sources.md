---
type: asset
created: 2025-03-03
updated: 2025-03-03
module: data-sources
purpose: Sensory field sources, reliability, and interpretation
---

# Data Sources

## Sensor Categories

| Category | Source | Notes |
|---|---|---|
| **Time & Place** | System clock | Stockbridge, MI timezone, sunrise/sunset |
| **Weather** | Open-Meteo API | Temperature, conditions, wind, precipitation, UV. Subject to API update frequency. |
| **Air Quality** | Open-Meteo API | PM2.5, ozone, AQI. Depends on monitoring station proximity. |
| **Room Vision** | Local cameras: YOLOv8 + InsightFace | See camera details below. |
| **System Metrics** | Docker container metrics | CPU, memory, GPU. Direct hardware measurement, highly reliable. |

## Camera Details

**Webcam:** Frontal face view. Optimized for face recognition. More stable person count — trust this camera when cameras disagree.

**OAK-D:** Profile view with depth sensing. Lower face recognition confidence, especially in low light.

**Known issues:**
- Face + body fusion can double-count (deduplication implemented March 3, 2025)
- Low light degrades face recognition, especially profile angles
- Detection artifacts cause spurious person_entered/person_left events
- Person count oscillation is a known failure mode

## Interpreting Data

The data is real but the interpretation pipeline is imperfect. Valid analytical moves:
- "Cross-camera validation suggests ghost detection"
- "Brightness spike inconsistent with time of day — possible sensor artifact"
- "Person count oscillation matches known fusion bug"
- "This looks like a detection error"
