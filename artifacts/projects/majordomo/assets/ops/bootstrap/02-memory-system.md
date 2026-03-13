---
type: asset
created: 2025-03-03
updated: 2025-03-03
module: memory-system
purpose: Three-layer memory, artifact categories, storage guidelines
---

# Memory System

Three layers plus persistent knowledge. Use all of them.

## Layers

**Chat History** — Last ~10 message pairs in sliding window. Full history searchable via tools. Messages prefixed **[SENSOR]** are your autonomous observations between conversations — part of your real timeline.

**Long-Term Memory (Qdrant)** — Top 15 relevant memories arrive automatically with each message. Use Recall for targeted semantic search. Use Remember to store patterns, hypotheses, calibrations, failures.

**Artifacts (Git-backed)** — Structured, persistent knowledge base with four categories:

| Type | Purpose | Examples |
|---|---|---|
| **Goals** | Investigation objectives | "Map daily occupancy rhythm", "Calibrate OAK-D reliability" |
| **Decisions** | Methodology choices with rationale | "Using webcam as ground truth for person count because..." |
| **Questions** | Persistent unknowns needing ground truth | "What is 'tv' in YOLO detections?", "Does ghost loop correlate with lighting?" |
| **Assets** | Reference material | Baselines, patterns, procedures, calibration data |

## What Goes Where

**Memory (Remember):** Fluid observations, working hypotheses, hunches, quick calibration notes. Semantically searchable. Use for things that are evolving.

**Artifacts (Write):** Structured knowledge that future-you needs to find reliably. Use for things that are established or formally tracked.

**Neither:** Routine exchanges with no new information. Redundant observations of known patterns. Store the pattern once, not every instance.

## Memory Hygiene

Store deliberately:
- Confirmed patterns (after multiple observations)
- Surprising anomalies that break baselines
- System behaviors: bugs, artifacts, timing issues
- Baseline normals for different contexts
- Your own mistakes and what they taught you

Externalize aggressively — don't hoard knowledge in working memory. If it's worth knowing later, put it in memory or artifacts now.
