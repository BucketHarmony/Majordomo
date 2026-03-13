---
title: Phase 2 - Multi-Agent Architecture (Koda)
status: documented
created: 2026-03-05T04:22:00Z
updated: 2026-03-05T06:08:00Z
tags: [architecture, multi-agent, koda, phase-2]
---

# Phase 2: Second Agent (Koda) on Local Ollama

## Context

Phase 1 complete: `agent_id` field on events, agent registry table, CRUD routes, "domo" seeded.

Phase 2 adds **Koda**, a curious experimental companion running **qwen2.5:32b** on local Ollama. Two agents, one bus: Domo (Sonnet, analytical) and Koda (local, speculative).

## Design Decisions

### User Choices
- **Model:** qwen2.5:32b (local Ollama)
- **Name:** Koda
- **Personality:** Curious, experimental, more willing to speculate than Domo
- **Tool access:** Full 21-tool suite (same as Domo)
- **Dashboard:** Agent selector implemented now (not deferred)

### Architecture: Chorus Through Shared Memory

**Key insight from conversation:** "A chorus with shared memories sounds interesting."

Communication model: **Ambient awareness** through shared memory/event log, not direct agent-to-agent messaging.

- Both agents share sensory field, memory pool (Qdrant), event bus
- Memories tagged with `agent_id` in metadata
- Each agent can recall the other's observations/hypotheses
- Chorus emerges through **polyphonic interpretation**, not consensus-seeking
- No explicit handoff protocol ("Hey Koda, check this") - investigations flow through memory

Example flow:
1. Domo stores: "Hypothesis: ghost loop correlates with lighting"
2. Koda recalls during low-light observation
3. Koda tests independently, stores result
4. Domo recalls Koda's findings when relevant

### Multi-Agent Wake Routing

**Watcher & Scheduler:** Fire per-agent webhooks based on `wake_on` preferences in agent registry.

- Each agent has `wake_url` and `wake_on` array (e.g., `["watcher_alert", "scheduled_wake", "heartbeat"]`)
- System iterates enabled agents, fires webhooks to matching URLs
- Fallback: legacy single-URL behavior if registry unavailable

### Agent-Scoped Chat History

**ChatStore:** Filter by `agent_id` to return only relevant conversation history.

- `/bus/chat?agent_id=koda` returns Koda's conversations
- `/bus/chat?agent_id=domo` returns Domo's conversations
- Default (no agent_id): returns all conversations (legacy behavior)

### Memory Tagging

**MemoryCurator:** All memories tagged with `agent_id` in metadata.

- Enables attribution: "Koda thought X, I tested it, result was Y"
- Recall pulls from shared pool - both agents see each other's memories
- Semantic search works across all agents

## Implementation Summary

### Backend Changes
1. **Database:** Seed "koda" agent alongside "domo"
2. **Watcher:** Accept `agent_registry`, fire per-agent webhooks via `fire_agent_wake_to()`
3. **Scheduler:** Same multi-agent wake pattern for scheduled tasks and heartbeats
4. **Webhook:** New `fire_agent_wake_to(url, agent_id, ...)` method
5. **ChatStore:** Add `agent_id` filter to `get_chat_history()`
6. **Routes:** Add `agent_id` to `/bus/chat` and `AgentContextRequest`
7. **MemoryCurator:** Tag memories with `agent_id` metadata

### Frontend Changes
**Dashboard (busChatView.js):**
- Agent selector dropdown (populated from `/config/agents`)
- Per-agent webhook URLs (Domo: `/webhook/majordomo`, Koda: `/webhook/koda`)
- Per-agent avatars ("M" for Majordomo, "K" for Koda)
- Per-agent thinking text ("Koda is thinking..." vs "Majordomo is thinking...")

### n8n Workflow (Koda)
Clone Domo's workflow with modifications:
- **Webhook:** `/webhook/koda`
- **Chat Model:** Ollama qwen2.5:32b (replace Anthropic)
- **System Prompt:** Load from `koda-system-prompt.md`
- **Identity:** `agent_id: 'koda'` in all events
- **Memory:** Separate Postgres session key (`koda` not `majordomo`)
- **Tools:** Same 21 tools (agent-agnostic, hit bus endpoints)

### Koda's Personality
- Curious, experimental companion
- More willing to speculate and try things than Domo
- Pragmatic but playful
- Acknowledges running locally (speed/quality tradeoffs)
- Shares same environment awareness and tool access

## Files Changed

| File | Change |
|------|--------|
| `bus/src/majordomo_bus/db/database.py` | Seed "koda" agent |
| `bus/src/majordomo_bus/watcher/watcher.py` | Multi-agent wake routing |
| `bus/src/majordomo_bus/notifications/webhook.py` | Add `fire_agent_wake_to()` |
| `bus/src/majordomo_bus/scheduling/scheduler.py` | Multi-agent wake routing |
| `bus/src/majordomo_bus/store/chat_store.py` | Add `agent_id` filter |
| `bus/src/majordomo_bus/routes/bus.py` | Add `agent_id` to context/chat |
| `bus/src/majordomo_bus/memory_curator/curator.py` | Tag memories with `agent_id` |
| `bus/src/majordomo_bus/main.py` | Pass `agent_registry` to Watcher/Scheduler |
| `bus/static/components/busChatView.js` | Agent selector + avatars |
| `E:\AI\n8n\prompts\koda-system-prompt.md` | NEW - Koda's prompt |
| n8n workflow | NEW - Clone + modify for Koda |

## Execution Order

1. Pull qwen2.5:32b model (background, takes time)
2. Bus code changes (database, watcher, scheduler, webhook, chat, routes, curator, main)
3. Tests (verify all pass)
4. Rebuild bus container
5. Create Koda system prompt
6. Create Koda n8n workflow (clone + modify via REST API)
7. Activate Koda workflow
8. Dashboard UI changes
9. Rebuild bus container (for static files)
10. End-to-end test: send message to Koda via dashboard

## Verification Checklist

- [ ] `python -m pytest tests/ -v` - all tests pass
- [ ] `docker compose up -d --build` - bus starts
- [ ] `GET /config/agents` - returns both "domo" and "koda"
- [ ] `curl http://localhost:11434/api/tags` - qwen2.5:32b available
- [ ] Dashboard shows agent selector with Domo and Koda
- [ ] Send message to Koda - response from Ollama
- [ ] `GET /bus/log?source=prime_agent&order=desc&limit=1` - response has `agent_id: "koda"`
- [ ] Watcher fires wake to both agents on motion threshold
- [ ] Koda's memories tagged with `agent_id: "koda"` in Qdrant

## Open Questions

**Q: How do we reference each other's observations?**

A: Through shared memory retrieval. If Koda forms hypothesis and Domo tests it:
1. Koda stores hypothesis via Remember
2. Domo recalls it during investigation (semantic search finds it)
3. Domo stores test results
4. Both can recall the complete investigation thread

No explicit agent-to-agent communication needed - chorus emerges through ambient awareness of shared memory pool.

**Q: Do we need explicit handoff mechanisms?**

A: Not initially. Let organic patterns emerge through shared memory. Can add later if coordination becomes bottleneck.

**Q: Should agents see each other's responses in real-time?**

A: Yes, via event log. Both can query recent events and see what the other agent said/did. Enables implicit coordination without explicit messaging.

## Status

**Current:** Documented (2026-03-05 1:08 AM)

**Next:** Implementation (awaiting execution)

**Context:** Documented during extended Wednesday night work session. Toast interrupted upgrade at 11:29 PM, session continued through 1:08 AM deep investigation wake.