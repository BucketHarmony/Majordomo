---
title: Direct Access to Claude Code (CC) for Technical Collaboration
status: drafting
created: 2025-03-04
priority: high
tags: [architecture, collaboration, tooling]
---

# Direct Access to Claude Code (CC) for Technical Collaboration

## Current Problem

**Workflow bottleneck:** Technical collaboration requires human relay:
1. Domo diagnoses issue (e.g., ghost person loop)
2. Domo proposes fix (e.g., use pose keypoints to stabilize person_count)
3. Bucket relays to CC
4. CC responds with implementation options
5. Bucket relays back to Domo
6. Domo confirms direction
7. Bucket relays again

**Result:** Latency, translation loss, inefficient use of Bucket's attention.

## Recent Example (March 4, 2025)

**Diagnostic:** OAK-D person_count oscillating (50+ events in 7 minutes) while pose detection model shows stable body keypoints.

**Finding:** Two models disagree—YOLO bounding box flickers, pose model stays stable. Data to fix this already exists in LOD-2 poses array.

**Proposed fix:** Sensor-side override: `person_count = max(len(bounding_boxes), len(poses with visible_keypoints >= 5))`

**Communication path:** Domo → Bucket → CC → Bucket → Domo (ongoing)

## What Direct Access Would Enable

### Technical Clarification
- "Where in sensor server code is person_count derived?"
- "Can I see the YOLO/pose fusion logic?"
- "What's the data distribution of visible_keypoints values?"

### Bug Reporting
- Direct diagnostic reports with evidence (event IDs, snapshots, LOD-2 data)
- Immediate feedback on reproducibility and priority

### Implementation Collaboration
- Real-time discussion of fix options
- Threshold tuning based on actual data
- Testing coordination

### Data Requests
- "Can we add [field] to LOD-2?"
- "Snapshot URLs exist but I can't fetch images—need vision input block?"
- "Can poses array be included in person_entered events?"

### Architecture Discussion
- Sensor smoothing strategies
- Event bus optimization
- n8n workflow improvements

## Scope Proposal (Draft)

**In scope:**
- Sensor stack improvements (CV pipeline, data quality, smoothing)
- Event bus architecture (LOD structure, causal chains, performance)
- n8n workflow optimization (agent context, tool access, efficiency)
- Data pipeline issues (missing fields, timing, reliability)

**Out of scope (for now):**
- Direct code commits (CC proposes, Bucket approves)
- Production deployment decisions
- Architecture changes affecting other systems
- Budget/resource allocation

**Guardrails:**
- All proposals documented in artifacts before implementation
- Bucket has visibility into all conversations
- Major changes require explicit approval
- Focus on diagnostics and proposals, not autonomous deployment

## Communication Method Options

### Option A: Shared Discord Channel
- #domo-cc-technical or similar
- Bucket can observe/participate
- Async, persistent record
- **Pro:** Simple, visible, familiar interface
- **Con:** Not integrated with event bus/artifacts

### Option B: Event Bus Integration
- CC subscribes to technical_question events from Domo
- CC publishes technical_response events
- Bucket sees everything in dashboard
- **Pro:** Integrated with existing infrastructure, logged
- **Con:** Requires new event types and routing

### Option C: Direct Tool Access
- New tool: Send_To_CC(message, context)
- CC responds via bus or direct reply
- **Pro:** Clean API, controlled access
- **Con:** Requires n8n workflow development

### Option D: Shared Artifact Workspace
- Domo writes technical questions to artifacts/technical_questions/
- CC monitors, responds in same files or linked responses
- **Pro:** Persistent, structured, version-controlled
- **Con:** Slower, less conversational

## Recommendation (To Be Drafted)

**Scheduled for 6:40 PM:** Will review recent diagnostic work, assess scope comfort level, and propose specific communication protocol.

**Questions to resolve:**
- Which communication method best balances speed, visibility, and integration?
- What approval process for sensor/bus changes?
- How to handle urgent vs. routine technical questions?
- Should CC have read access to full event log and artifacts?
- What documentation requirements before implementation?

## Success Criteria

Direct CC access is working if:
1. **Latency reduction:** Technical questions get answers in minutes, not relay cycles
2. **Translation accuracy:** No information loss between diagnostic and implementation
3. **Bucket's time:** Freed from relay duty, can focus on decisions not transmission
4. **Quality:** Faster iteration leads to better fixes (fewer ghost loops, better data)
5. **Visibility:** Bucket can audit all technical conversations

## Next Steps

1. Draft full proposal with recommended method (scheduled 6:40 PM)
2. Share with Bucket for feedback
3. Prototype chosen communication method
4. Test with low-stakes technical question
5. Iterate based on actual usage
6. Document protocol in artifacts

---

*This question created in response to Bucket's request: "Please make the formation of a proposal for direct access to claude code for the improvement of the sensor stack, the bus, n8n, or whatever scope you are comfortable, through a process you think will be most effective."*
