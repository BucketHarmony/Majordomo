# Multi-Agent Bus Design

## Question: Separate Bus or Shared Bus?

**Recommendation: Shared bus, with addressing.**

A second bus would mean duplicated sensor data, duplicated event history, duplicated memory, and no way for agents to see each other's work. The whole point of the bus is "single source of truth" — splitting it defeats the architecture.

Instead: keep one bus, add lightweight addressing so events can target a specific agent or broadcast to all.

---

## Current State: What Assumes Single Agent

| Component | Assumption | Severity |
|-----------|-----------|----------|
| `EventSource.PRIME_AGENT` enum | Only one agent identity exists | **High** |
| `ChatStore.get_chat_history()` | Hardcoded `source = 'prime_agent'` for response matching | **High** |
| `MemoryCurator._on_event()` | Only curates `PRIME_AGENT` responses | **High** |
| `WebhookNotifier` | Single `agent_wake_url` for all wakeups | Medium |
| `AgentContextRequest` | No `agent_id` field — returns same context to everyone | Medium |
| `ChatPair` model | No field identifying which agent responded | Medium |
| Scheduler tasks | No `assigned_to` — all tasks wake the same webhook | Low |

---

## Proposed Design: Addressed Events

### Core Change: `agent_id` Field

Add one optional field to `EventCreate` and `Event`:

```python
agent_id: str | None = None  # "domo", "local-llama", etc.
```

**Not a new source enum.** All agents use `source = EventSource.AGENT` (rename from `PRIME_AGENT`). The `agent_id` string distinguishes them. This avoids a combinatorial explosion of enum values as agents are added.

### Addressing Model

Events can be:
- **Broadcast** (`agent_id = None`) — all agents see it (sensor readings, human messages)
- **Addressed** (`agent_id = "domo"`) — intended for a specific agent (responses, scheduled wakes)

Human messages carry a new lod_1 field:
```python
lod_1 = {"text": "...", "channel": "dashboard", "addressed_to": "domo"}
```

If `addressed_to` is null, all agents may respond. If set, only that agent should respond. The bus doesn't enforce this — agents are responsible for checking.

### Agent Registry

A new config table or in-memory registry:

```python
agents = {
    "domo": {
        "type": "remote",        # calls external API (n8n/Anthropic)
        "wake_url": "http://n8n:5678/webhook/majordomo",
        "model": "claude-sonnet-4-5",
        "memory_enabled": True,
    },
    "local-llama": {
        "type": "local",         # calls local Ollama
        "wake_url": "http://n8n:5678/webhook/local-llama",  # or direct Ollama
        "model": "llama3.1:70b",
        "memory_enabled": False,  # start without memory curation
    },
}
```

Registered at startup via config, not hardcoded in source.

---

## Local Ollama Agent: Integration Options

### Option A: Separate n8n Workflow (Recommended to Start)

Mirror the Domo workflow but swap the Chat Model node:
- Same webhook trigger pattern
- Same Build Agent Prompt (or simplified version)
- Anthropic Chat Model node replaced with Ollama Chat Model node
- Same or subset of tools
- Responses posted back to bus with `agent_id = "local-llama"`

**Pros:** Independent, can iterate without breaking Domo, easy to A/B test.
**Cons:** Duplicated workflow logic.

### Option B: Single n8n Workflow with Router

One webhook, a Switch node that routes by `agent_id`:
- `agent_id = "domo"` branch uses Anthropic
- `agent_id = "local-llama"` branch uses Ollama
- Shared Build Agent Prompt and tool definitions

**Pros:** DRY, single maintenance point.
**Cons:** Coupled — breaking one agent's branch can affect the other.

### Option C: Direct Bus-to-Ollama (No n8n)

The bus calls Ollama directly (like it calls Haiku via LLM Gateway):
- New `OllamaGateway` class alongside `LLMGateway`
- Bus subscribes the local agent, calls Ollama on wake, publishes response
- No n8n in the loop

**Pros:** Lowest latency, simplest infrastructure.
**Cons:** Loses n8n's tool-use agent loop (the local model couldn't call bus tools without building that plumbing in Python).

### Recommendation

**Start with Option A.** Duplicate the workflow, swap the model. It's the fastest path to a working second agent. Consolidate to Option B later if the workflows converge.

---

## What Changes, By Layer

### 1. Event Model (small)

```python
class EventSource(str, enum.Enum):
    SENSOR = "sensor"
    HUMAN = "human"
    AGENT = "agent"           # renamed from PRIME_AGENT
    WATCHER = "watcher"
    MEMORY_CURATOR = "memory_curator"
    HEARTBEAT = "heartbeat"
    SCHEDULER = "scheduler"
    LLM_GATEWAY = "llm_gateway"

class EventCreate(BaseModel):
    agent_id: str | None = None   # NEW — "domo", "local-llama", etc.
    # ... rest unchanged
```

Add `agent_id TEXT` column to events table. Backward-compatible (nullable).

Keep `PRIME_AGENT` as an alias during migration: `PRIME_AGENT = "agent"`.

### 2. Chat Store (medium)

```python
async def get_chat_history(self, last=10, agent_id=None):
    # If agent_id specified, only return that agent's responses
    # If None, return all agent responses (broadcast view)
    agent_filter = "AND agent_id = ?" if agent_id else ""
```

`ChatPair` gains `agent_id: str | None` to identify the responder.

### 3. Agent-Context Endpoint (small)

```python
class AgentContextRequest(BaseModel):
    agent_id: str | None = None  # NEW — which agent is asking
    # ... rest unchanged
```

Uses `agent_id` to:
- Filter chat history to this agent's conversations
- Return only tasks assigned to this agent
- Include agent-specific config (model name, capabilities)

### 4. Memory Curator (small)

Remove hardcoded `PRIME_AGENT` check:
```python
if event.source == EventSource.AGENT and event.type == EventType.RESPONSE:
    # Curate for any agent (or check agent_id against config)
```

Store `agent_id` in memory metadata so recall can be agent-aware.

### 5. Watcher / Scheduler Webhooks (medium)

Consult agent registry for webhook URLs:
```python
for agent in registry.get_wakeable_agents():
    await webhook.fire_agent_wake(
        url=agent["wake_url"],
        agent_id=agent["id"],
        event_id=assessment.id,
        ...
    )
```

Decision: wake ALL agents on notable events, or route by rules? Start with "wake all" — each agent decides whether to respond.

### 6. Human Message Routing (UX decision)

How does the human choose which agent to talk to?

Options:
- **Prefix convention:** `@domo how are you` / `@llama what do you think`
- **Dashboard selector:** dropdown or toggle for active agent
- **Default + override:** All messages go to default agent unless prefixed
- **Broadcast mode:** Both agents see the message, both may respond

**Recommendation:** Default agent (Domo) + `@agent` prefix to address others. Unaddressed messages go to the default. A `/switch` command could change the default.

---

## Conversation Threading

This is the trickiest part. Currently, a human message gets one response via `parent_id`. With two agents:

### Option 1: Sequential (Recommended to Start)
Human message is addressed to one agent. That agent responds with `parent_id` pointing to the human message. The other agent doesn't respond unless addressed.

```
human msg (addressed_to: "domo") → domo response (parent_id: msg, agent_id: "domo")
```

Clean, simple, existing ChatPair model works with minor changes.

### Option 2: Parallel Responses
Human message is broadcast. Both agents respond. Two responses with same `parent_id`.

```
human msg (addressed_to: null) → domo response (parent_id: msg, agent_id: "domo")
                                → llama response (parent_id: msg, agent_id: "local-llama")
```

ChatPair becomes `ChatGroup` with multiple responses. More complex but enables A/B comparison.

### Option 3: Agent-to-Agent
Agents can address each other:
```
human msg → domo response → local-llama commentary on domo's response
```

Interesting but complex. Defer to later.

---

## Migration Path

### Phase 1: Add agent_id (no breaking changes)
1. Add `agent_id` column to events table (nullable)
2. Add `agent_id` to EventCreate/Event/EventResponse models
3. Existing events have `agent_id = NULL` (treated as "domo" for backward compat)
4. n8n workflow starts sending `agent_id: "domo"` in response events
5. All existing behavior unchanged

### Phase 2: Second Agent
1. Create local-llama n8n workflow (clone of Domo, swap model node)
2. Add agent registry to bus config
3. Update ChatStore to filter by `agent_id`
4. Update AgentContextRequest with `agent_id` parameter
5. Update MemoryCurator to handle any agent
6. Add `@agent` prefix parsing in message publishing

### Phase 3: Polish
1. Dashboard agent selector
2. Per-agent memory configuration
3. Agent-to-agent messaging
4. Watcher routing rules (which agents wake for which events)
5. Per-agent token budgets and cost tracking

---

## What NOT to Change

- **Event store schema** — one events table, not per-agent tables
- **Bus as broadcast medium** — agents filter, bus doesn't route
- **SQLite single-process** — no need for message queues
- **Sensor data** — goes to all agents equally
- **LOD system** — unchanged, agents request the LOD they need

---

## Estimated Effort

| Phase | Scope | Effort |
|-------|-------|--------|
| Phase 1 | Add agent_id field, no behavior change | ~2 hours |
| Phase 2 | Working second agent, basic routing | ~4-6 hours |
| Phase 3 | Polish, dashboard, memory per-agent | ~8+ hours |

Phase 1 + 2 gets a working local Ollama agent on the bus alongside Domo.
