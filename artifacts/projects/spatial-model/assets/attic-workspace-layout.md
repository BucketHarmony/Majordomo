---
title: Spatial Model - Attic Workspace
type: asset
category: spatial_reference
created: 2025-03-05
confidence: HIGH (structure), MEDIUM (dimensions), LOW (door location)
status: active
source: Bucket's direct documentation
---

# Spatial Model: Attic Workspace

## Room Geometry

- **Type:** Gabled attic room, second floor
- **Dimensions (estimated):** 14ft (E-W across gable) × 18ft (N-S along ridge)
- **Ceiling:** Peaked along N-S center axis. ~9ft at ridge, sloping to ~4.5ft at knee walls on E and W sides.
- **Walls:** Wood-paneled throughout (floor, walls, ceiling)
- **Floor:** Wood
- **Usable floor area:** Reduced by ceiling slope — full standing height only in center ~8ft band

## Coordinate System

**Origin:** Southwest corner, floor level

**Axes:**
- **X-axis:** Runs east (0–14ft)
- **Y-axis:** Runs north (0–18ft)
- **Z-axis:** Runs up (0–9ft at peak)

## Structural Features

### Windows

| ID | Wall | Position (est.) | Size | Style | Confidence |
|----|------|-----------------|------|-------|------------|
| W-A | East | x:14, y:10, z:3.5 | ~3ft × 2.5ft | 6-pane divided light | HIGH |
| W-B | East | x:14, y:5, z:3.5 | ~3ft × 2.5ft | Divided light | MEDIUM |
| W-C | West | x:0, y:10, z:3.5 | unknown | unknown | LOW |

**Notes:** All windows set into knee walls, below ceiling slope. Night-dark in captures — no exterior light cues.

### Door

| ID | Wall | Position (est.) | Notes | Confidence |
|----|------|-----------------|-------|------------|
| D-A | North or West | x:3, y:14, z:0 | Dark vertical rectangle visible in CAM-2 background (NW of Bucket). Probable stair access from below. | LOW-MEDIUM |

## Furniture and Fixed Objects

### Primary Workstation

- **Location:** SE quadrant of room. Approx x:9–14, y:2–7
- **Desk surface:** ~5ft wide × 2.5ft deep, oriented along east wall or SE corner
- **Primary monitor:** On desk, facing NW toward Bucket. Detected as "tv 0.91" by YOLO. Displays code editor / terminal.
- **4090 Desktop tower:** On or near desk, SE area. OAK-D Lite (CAM-1) mounted on top.
- **Chair:** Office chair, positioned at approx x:8, y:6. Bucket's seated position, facing SE toward monitors.

### Secondary Surface / Laptop Station

- **Location:** SE corner, near CAM-2. Approx x:11–14, y:1–4
- **Contents:** 2 laptops (detected 0.59, 0.44), bottles (0.65, 0.40)
- **Relationship to primary desk:** Adjacent, possibly L-shaped extension or separate small table

## Camera Positions

### CAM-1 (OAK-D Lite)

- **Position:** Approx x:11, y:5, z:5 (SE quadrant, on top of 4090 desktop tower)
- **Mounting:** Sitting on top of the 4090 GPU desktop tower
- **Facing:** Northwest (~315° from north)
- **FOV:** Wide — captures nearly full room width
- **Capabilities:** YOLO object detection (person, tv, cup), depth sensing
- **Observations from this angle:** Sees Bucket from behind/side. Captures desk, monitor, cups, east-wall windows, west-wall clutter zone. Person confidence degrades (0.66) due to rear view.
- **Notable:** The 4090 tower is a fixed landmark in the SE workspace area.

### CAM-2 (Webcam — Face Recognition)

- **Position:** Approx x:13, y:2, z:4 (SE corner of room)
- **Mounting:** Desk-mounted, monitor-top, or corner shelf
- **Facing:** Northwest (~315° from north)
- **FOV:** Narrower — framed for face-distance capture
- **Capabilities:** YOLO object detection, face recognition, demographic estimation (age/gender)
- **Observations from this angle:** Sees Bucket face-on. Captures room behind Bucket (garments, door, west wall, NW area). Person confidence high (0.94) with frontal face. Face ID succeeds: "bucket". Demographic estimate: "~61 F" (gender classification unreliable — long hair bias in training data).

### Camera Relationship

- Both cameras are in the **SE quadrant** of the room, facing **NW**
- Both point directly at Bucket's seated position
- CAM-1 (OAK-D on 4090 tower) is slightly offset from CAM-2 (webcam in SE corner) — different angle on same target
- CAM-1 captures Bucket from behind/side; CAM-2 captures Bucket face-on
- **Combined coverage:** Strong overlap on Bucket's position, good NW room coverage behind Bucket, limited coverage of SE corner itself (behind both cameras)
- **Blind spots:** SE corner (behind both cameras), directly below the 4090 tower

## Clutter Zones

### Zone C-1: West Wall Storage (HIGH confidence)

- **Location:** x:0–3, y:8–16
- **Contents:** Boxes, hardware, supplies, miscellaneous items
- **Visible in:** CAM-1 far-left background
- **Density:** High. Stacked. Knee-wall height limits vertical storage.

### Zone C-2: Desk Surface (HIGH confidence)

- **Location:** x:9–13, y:3–6
- **Contents:** 3+ cups/glasses (detected 0.77, 0.55, 0.86), bottles, misc items
- **Notes:** Active use area. Cups cluster between seated position and monitor.

### Zone C-3: Hanging Garments (MEDIUM confidence)

- **Location:** Approx x:3–5, y:10–14 (NW quadrant, behind Bucket)
- **Contents:** Clothing on hooks or rod. Red garment prominent in CAM-2 frame.
- **Notes:** Visible in CAM-2 background (NW of Bucket). Possibly on freestanding rack or wall hooks.

### Zone C-4: Floor Clutter Near Laptops (MEDIUM confidence)

- **Location:** x:11–14, y:1–4, z:0 (SE corner, below secondary surface)
- **Contents:** Bottles, bowl (detected 0.40), misc items on or below secondary surface
- **Visible in:** CAM-2 lower-right

## Environmental Conditions

- **Lighting:** Low ambient. Primary light source is monitor(s). Overhead light visible in CAM-2 (single bulb, NW area). No natural light during nighttime captures.
- **Temperature:** Not directly measured from cameras. Attic space in Michigan late winter — expect cooler ambient temps and variable insulation.
- **Season/time context:** Michigan, late winter. Nighttime captures show artificial lighting only.

## Occupancy Pattern

- **Primary occupant:** Bucket. Seated at primary workstation.
- **Typical orientation:** Facing SE (toward monitors and cameras)
- **Known accessories:** Over-ear headphones (visible CAM-1)
- **Typical activity:** Working at computer (code editor visible on monitor)
- **Depth when seated:** ~2.1m (2137mm) from OAK-D camera

## Visitor Patterns

- **Nyx:** Brief visits (~1 min occasional). Position during visits unknown — causes person count spikes to 2-4.
- **Girlfriend:** Rare visits
- **Cleaner Jess:** Rare visits
- **Entry point:** Likely through door D-A (NW area)

## Confidence Notes

This spatial model is extrapolated from two camera frames plus direct documentation from Bucket. All dimensions are estimates derived from human-scale references (seated adult height, typical furniture proportions, window sizing).

**Highest confidence:** Relative positions of desk, cameras, and Bucket. Camera mounting (OAK-D on 4090 tower). Room type (gabled attic).

**Medium confidence:** Room dimensions (14×18ft). Window positions. Clutter zone locations.

**Lowest confidence:** Door placement. West-wall features. Absolute measurements.

**Model should be updated as additional camera angles or measurements become available.**

## Depth Sensing Calibration

**OAK-D typical readings when Bucket seated at desk:**
- ~2100-2200mm (2.1-2.2m) = normal seated position
- Variations indicate leaning forward/back or standing

**Depth + person count correlation:**
- 1 person + 2100mm depth = Bucket at desk (normal)
- 2+ persons + varying depths = visitor present
- 0 persons = room empty or detection failure

## Object Detection Reference

**"tv" object = Primary monitor** (main computer display, not television)

**Common detections:**
- Person: Bucket (confidence varies by angle: CAM-2 frontal ~0.94, CAM-1 rear ~0.66)
- tv: Primary monitor
- cup: Multiple on desk surface
- laptop: Secondary surface (2 detected)
- bottle: Desk and floor areas
- bowl: Floor near secondary surface

**Object flickering pattern:** Objects near detection threshold may appear/disappear with motion, occlusion, or lighting changes. Not necessarily actual object movement.
