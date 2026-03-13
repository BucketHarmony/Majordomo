---
title: "Koda Second Agent on Local Ollama"
decision_date: 2025-03-05
status: planned
tags: [architecture, multi-agent, ollama, koda]
---

# Decision: Add Koda as Second Agent on Local Ollama

**Date:** March 5, 2025  
**Status:** Planned  
**Scope:** Phase 2 — Multi-agent architecture

## Context

Phase 1 complete: `agent_id` field on events, agent registry table, CRUD routes, "domo" seeded. Now adding Koda, a second agent running locally on Ollama (qwen2.5:32b) to give the user two agents on one bus: Domo (Sonnet, analytical) and Koda (local, speculative, experimental).

## Decision

### Agent Identity
- **Name:** Koda
- **Model:** qwen2.5:32b (Ollama local)
- **Personality:** Curious, experimental companion. More willing to speculate and try things than Domo. Pragmatic but playful.
- **Tool access:** Full 21-tool suite (same as Domo)
- **Wake triggers:** watcher_alert, scheduled_wake, human_addressed, heartbeat
- **Webhook:** http://n8n:5678/webhook/koda

### Architecture Changes

**Multi-agent wake routing:**
- Watcher and Scheduler accept `agent_registry` dependency
- Fire webhooks per-agent based on `wake_on` subscriptions
- New `webhook.fire_agent_wake_to(url, event_id, summary, priority, agent_id)` method

**Agent-scoped chat history:**
- `ChatStore.get_chat_history(last=10, agent_id=None)` filters by agent_id
- `/bus/chat?agent_id=koda` returns Koda's conversation thread
- `AgentContextRequest` includes `agent_id` field

**Memory tagging:**
- MemoryCurator tags all stored memories with `agent_id` in metadata
- Enables per-agent memory retrieval and analysis

**Dashboard agent selector:**
- Dropdown in chat input bar populated from `/config/agents`
- Routes messages to correct webhook based on selection
- Per-agent avatars (Domo = "M", Koda = "K")
- Per-agent "thinking..." text

### Implementation Files

| File | Change |
|------|--------|
| `database.py` | Seed "koda" agent alongside "domo" |
| `watcher.py` | Accept agent_registry, fire per-agent webhooks |
| `webhook.py` | Add `fire_agent_wake_to(url, ...)` method |
| `scheduler.py` | Accept agent_registry, fire per-agent wakes |
| `chat_store.py` | Add `agent_id` filter to `get_chat_history()` |
| `routes/bus.py` | Add `agent_id` to `AgentContextRequest`, chat endpoint |
| `curator.py` | Tag memories with `agent_id` |
| `main.py` | Pass agent_registry to Watcher and Scheduler |
| `busChatView.js` | Agent selector dropdown, per-agent avatars |
| `koda-system-prompt.md` | NEW — Koda's personality prompt |
| n8n workflow | Clone Domo workflow, swap to Ollama model |

### Execution Order

1. Pull qwen2.5:32b model (background, takes time)
2. Bus code changes (database, watcher, scheduler, webhook, chat store, routes, curator, main.py)
3. Tests — verify all pass
4. Rebuild bus container
5. Create Koda system prompt
6. Create Koda n8n workflow (clone + modify via REST API)
7. Activate Koda workflow
8. Dashboard UI changes
9. Rebuild bus container again (for static files)
10. End-to-end test: send message to Koda via dashboard

### Verification Checklist

- [ ] `python -m pytest tests/ -v` — all tests pass
- [ ] `docker compose up -d --build` — bus container starts
- [ ] `GET /config/agents` — returns both "domo" and "koda"
- [ ] `curl http://localhost:11434/api/tags` — qwen2.5:32b is available
- [ ] Dashboard Bus Chat shows agent selector with Domo and Koda
- [ ] Send message to Koda via dashboard — response comes back from Ollama
- [ ] `GET /bus/log?source=prime_agent&order=desc&limit=1` — response has `agent_id: "koda"`
- [ ] Watcher fires wake to both agents when motion threshold crossed
- [ ] Koda's memory decisions are tagged with `agent_id: "koda"` in Qdrant metadata

## Rationale

**Why local Ollama:**
- Faster iteration (no API costs)
- Experimentation-friendly (can try different models)
- Privacy for sensitive observations
- Complementary to Domo's analytical depth

**Why qwen2.5:32b:**
- Strong reasoning capability for 32B size
- Fast inference on local hardware
- Good balance of quality and speed

**Why same tool access:**
- Both agents need full sensory field
- Investigation requires all tools
- Personality differentiation comes from prompt, not capability restrictions

**Why agent_id in memories:**
- Enables per-agent memory retrieval
- Tracks which agent formed which hypotheses
- Future: agent-to-agent memory sharing or isolation

## Alternatives Considered

**Separate event buses per agent:**
- Rejected: Increases complexity, loses shared context
- Agents should see the same world, interpret differently

**Tool access restrictions per agent:**
- Rejected: Artificial capability limits don't match personality goals
- Both agents are investigators, just with different styles

**Single shared chat history:**
- Rejected: User needs to see which agent they're talking to
- Conversation threads should be agent-scoped

## Open Questions

- How should agents reference each other's observations?
- Should memories be shared or siloed?
- Does Koda need different wake thresholds than Domo?
- Should scheduled tasks specify which agent to wake?

## Related

- Phase 1: Agent Registry (0001-agent-registry.md)
- Koda system prompt: `/prompts/koda-system-prompt.md`
- Agent tools: All 21 tools remain agent-agnostic
