---
type: asset
created: 2026-03-03T20:02:00-05:00
source: Claude Web sensor image analysis
confidence: medium (extrapolated from two camera frames)
---

# Spatial Model: Attic Workspace

## Room Geometry

**Type:** Gabled attic room, second floor  
**Dimensions (estimated):** 14ft (E-W across gable) × 18ft (N-S along ridge)  
**Ceiling:** Peaked along N-S center axis. ~9ft at ridge, sloping to ~4.5ft at knee walls on E and W sides.  
**Walls:** Wood-paneled throughout (floor, walls, ceiling)  
**Floor:** Wood  
**Usable floor area:** Reduced by ceiling slope — full standing height only in center ~8ft band

## Coordinate System

**Origin:** Southwest corner, floor level  
**X-axis:** Runs east (0–14ft)  
**Y-axis:** Runs north (0–18ft)  
**Z-axis:** Runs up (0–9ft at peak)

## Structural Features

### Windows

| ID | Wall | Position (est.) | Size | Style | Confidence |
|----|------|-----------------|------|-------|------------|
| W-A | East | x:14, y:10, z:3.5 | ~3ft × 2.5ft | 6-pane divided light | HIGH |
| W-B | East | x:14, y:5, z:3.5 | ~3ft × 2.5ft | Divided light | MEDIUM |
| W-C | West | x:0, y:10, z:3.5 | unknown | unknown | LOW |

All windows are set into knee walls, below the ceiling slope. Night-dark in both captures — no exterior light cues.

### Door

| ID | Wall | Position (est.) | Notes | Confidence |
|----|------|-----------------|-------|------------|
| D-A | North or West | x:3, y:14, z:0 | Dark vertical rectangle visible in CAM-2 background (NW of Bucket). Probable stair access from below. | LOW-MEDIUM |

## Furniture and Fixed Objects

### Primary Workstation

**Location:** SE quadrant of room. Approx x:9–14, y:2–7  
**Desk surface:** ~5ft wide × 2.5ft deep, oriented along east wall or SE corner  
**Primary monitor:** On desk, facing NW toward Bucket. Detected as "tv 0.91" by YOLO. Displays code editor / terminal.  
**4090 Desktop tower:** On or near desk, SE area. OAK-D Lite (CAM-1) mounted on top.  
**Chair:** Office chair, positioned at approx x:8, y:6. Bucket's seated position, facing SE toward monitors.

### Secondary Surface / Laptop Station

**Location:** SE corner, near CAM-2. Approx x:11–14, y:1–4  
**Contents:** 2 laptops (detected 0.59, 0.44), bottles (0.65, 0.40)  
**Relationship to primary desk:** Adjacent, possibly L-shaped extension or separate small table

## Camera Positions

### CAM-1 (OAK-D Lite)

**Position:** Approx x:11, y:5, z:5 (SE quadrant, on top of 4090 desktop tower)  
**Mounting:** Sitting on top of the 4090 GPU desktop tower  
**Facing:** Northwest (~315° from north)  
**FOV:** Wide — captures nearly full room width  
**Capabilities:** YOLO object detection (person, tv, cup), depth sensing  

**Observations from this angle:** Sees Bucket from behind/side. Captures desk, monitor, cups, east-wall windows, west-wall clutter zone. Person confidence degrades (0.66) due to rear view.

**Notable:** The 4090 tower is a fixed landmark in the SE workspace area.

### CAM-2 (Webcam — Face Recognition)

**Position:** Approx x:13, y:2, z:4 (SE corner of room)  
**Mounting:** Desk-mounted, monitor-top, or corner shelf  
**Facing:** Northwest (~315° from north)  
**FOV:** Narrower — framed for face-distance capture  
**Capabilities:** YOLO object detection, face recognition, demographic estimation (age/gender)  

**Observations from this angle:** Sees Bucket face-on. Captures room behind Bucket (garments, door, west wall, NW area). Person confidence high (0.94) with frontal face. Face ID succeeds: "bucket". Demographic estimate: "~61 F" (gender classification unreliable — long hair bias in training data).

### Camera Relationship

- Both cameras are in the SE quadrant of the room, facing NW
- Both point directly at Bucket's seated position
- CAM-1 (OAK-D on 4090 tower) is slightly offset from CAM-2 (webcam in SE corner) — different angle on the same target
- CAM-1 captures Bucket from behind/side; CAM-2 captures Bucket face-on — this implies Bucket was oriented differently between captures, or the cameras have enough angular separation that one catches more profile/rear
- **Combined coverage:** Strong overlap on Bucket's position, good NW room coverage behind Bucket, limited coverage of the SE corner itself (behind both cameras)
- **Blind spots:** SE corner (behind both cameras), directly below the 4090 tower

## Clutter Zones

### Zone C-1: West Wall Storage (HIGH confidence)

**Location:** x:0–3, y:8–16  
**Contents:** Boxes, hardware, supplies, miscellaneous items  
**Visible in:** CAM-1 far-left background  
**Density:** High. Stacked. Knee-wall height limits vertical storage.

### Zone C-2: Desk Surface (HIGH confidence)

**Location:** x:9–13, y:3–6  
**Contents:** 3+ cups/glasses (detected 0.77, 0.55, 0.86), bottles, misc items  
**Notes:** Active use area. Cups cluster between seated position and monitor.

### Zone C-3: Hanging Garments (MEDIUM confidence)

**Location:** Approx x:3–5, y:10–14 (NW quadrant, behind Bucket)  
**Contents:** Clothing on hooks or rod. Red garment prominent in CAM-2 frame.  
**Notes:** Visible in CAM-2 background (NW of Bucket). Possibly on a freestanding rack or wall hooks.

### Zone C-4: Floor Clutter Near Laptops (MEDIUM confidence)

**Location:** x:11–14, y:1–4, z:0 (SE corner, below secondary surface)  
**Contents:** Bottles, bowl (detected 0.40), misc items on or below secondary surface  
**Visible in:** CAM-2 lower-right

## Environmental Conditions

**Lighting:** Low ambient. Primary light source is monitor(s). Overhead light visible in CAM-2 (single bulb, NW area). No natural light (nighttime capture).

**Temperature:** Not directly measured. Demographic overlay shows "~61 F" which is a misread age/gender estimate, not ambient temp.

**Season/time context:** Michigan, late winter, nighttime. Attic space — expect cooler ambient temps and variable insulation.

## Occupancy Pattern

**Primary occupant:** Bucket  
**Seated at:** Primary workstation  
**Typical orientation:** Facing SE (toward monitors and cameras)  
**Known accessories:** Over-ear headphones (visible CAM-1)  
**Activity at capture time:** Working at computer (code editor visible on monitor)

## Key Findings

### "TV" Mystery Solved
The "tv" object detected by YOLO (confidence 0.91) is the **primary monitor** at the workstation displaying code editor/terminal, not an actual television. This resolves previous investigation questions about TV appearance during work sessions.

### Detection Challenges
- **Low light environment:** Monitor is primary light source
- **Rear-view angles:** CAM-1 sees Bucket from behind (person confidence 0.66 vs CAM-2's 0.94)
- **Wood surfaces:** May affect depth sensing and detection
- **Night captures:** No natural light cues for spatial orientation

## Confidence Notes

This spatial model is extrapolated from two camera frames. All dimensions are estimates derived from human-scale references (seated adult height, typical furniture proportions, window sizing). 

**Highest confidence:** Relative positions of desk, cameras, and Bucket  
**Lowest confidence:** Door placement, room absolute dimensions, west-wall features

**Model should be updated as additional camera angles or measurements become available.**

## Investigation Applications

This model enables:
- Mapping OAK-D position codes to room coordinates
- Understanding camera coverage and blind spots
- Interpreting detection confidence based on viewing angles
- Spatial analysis of movement patterns
- Context for object detection (desk clutter vs storage zones)
- Lighting analysis (monitor glow, overhead fixture, natural light from windows)
