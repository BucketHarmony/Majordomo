---
type: open-question
status: open
priority: p1
created: 2026-03-03
updated: 2026-03-03
---

# Open Question: Camera Coverage Overlap

## Question

Do the webcam and OAK-D camera fields of view overlap, and if so, what area is covered by both cameras?

## Why This Matters

**Interpretation of camera disagreements depends on overlap:**

- **Complete overlap:** Both cameras see same space
  - Agreement expected when object present
  - Disagreement indicates detection error or occlusion
  - Can use for validation and triangulation

- **Partial overlap:** Some shared coverage, some unique per camera
  - Agreement expected only in overlap zone
  - Disagreement normal outside overlap
  - Need to know which zone for interpretation

- **No overlap:** Completely different coverage zones
  - Agreement unlikely (different spaces)
  - Disagreement is normal (expected)
  - Cameras provide complementary coverage, not redundancy

## Current Understanding

- Cameras are at different locations/angles (confirmed by Ken)
- Cannot assume agreement = validation
- Cannot assume disagreement = error
- Need overlap map to interpret correctly

## Investigation Needed

1. Where is each camera positioned physically?
2. What direction does each camera point?
3. What are the fields of view (horizontal/vertical angles)?
4. Do the coverage zones intersect?
5. If yes, what area is in the overlap zone?

## Related

- Goal: Understand spatial environment (0001)
- Waiting on: Camera placement measurements
- Blocks: Accurate interpretation of dual-camera observations
