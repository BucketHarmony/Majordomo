# Majordomo Bus API Reference

Base URL: `http://bus:8300` (from n8n/Docker) or `http://localhost:8300` (from host)

All timestamps are ISO 8601 UTC. All responses are JSON.

**Related docs:** [README](README.md) | [Architecture](ARCHITECTURE.md) | [Subsystems](SUBSYSTEMS.md) | [Deployment](DEPLOYMENT.md) | [n8n Integration](N8N_INTEGRATION.md)

---

## Concepts

### Event Model

Every event in the bus has these fields:

| Field | Type | Description |
|-------|------|-------------|
| `id` | string (UUID) | Unique event identifier |
| `timestamp` | datetime | When the event was created (UTC) |
| `source` | enum | Who created it (see Sources) |
| `type` | enum | What kind of event (see Types) |
| `parent_id` | string or null | Links to the event that caused this one (causal chain) |
| `priority` | enum | `routine`, `notable`, or `urgent` |
| `snapshot_url` | string or null | URL to a camera snapshot, if applicable |
| `data` | any | Event content at the requested LOD level |

### Sources

`sensor`, `human`, `prime_agent`, `watcher`, `memory_curator`, `heartbeat`, `scheduler`, `llm_gateway`

### Types

`sensor_reading`, `message`, `response`, `assessment`, `memory_decision`, `pulse`, `scheduled_wake`, `llm_call`, `observation`, `question`, `task`, `reflection`, `recall_query`

### Priorities

`routine` (default), `notable`, `urgent`

### LOD (Level of Detail)

Events store data at four levels of detail. When querying, you choose which level you want:

| LOD | Contains | Use when |
|-----|----------|----------|
| 0 | One-line summary string | Scanning many events, gap summaries |
| 1 | Structured context (JSON dict) | Normal investigation, agent context |
| 2 | Full detail (JSON dict) | Deep investigation |
| 3 | Raw/debug data (JSON dict) | Debugging only |

If a requested LOD level is null, the response falls back to the next available lower level.

---

## Endpoints

### Event Operations

#### POST /bus/event

Publish a new event to the bus.

**Body (JSON):**

```json
{
  "source": "prime_agent",
  "type": "observation",
  "parent_id": null,
  "priority": "routine",
  "lod_0": "Noticed the office has been dark for 3 hours",
  "lod_1": {"observation": "office dark", "duration_hours": 3, "confidence": 0.9},
  "lod_2": null,
  "lod_3": null
}
```

**Required fields:** `source`, `type`

**Returns:** The created event at LOD 0.

**Agent use cases:**
- Publish observations: things you notice that aren't direct replies
- Publish questions: things you want to investigate later
- Publish tasks: reminders to yourself
- Publish reflections: metacognitive notes

---

#### GET /bus/event/{event_id}

Retrieve a single event by ID.

**Query params:**

| Param | Type | Default | Description |
|-------|------|---------|-------------|
| `lod` | int (0-3) | 0 | Level of detail |

**Returns:** Single event object, or 404.

**Agent use case:** Drill into a specific event from a gap summary or search result to see more detail.

**Example:** `GET /bus/event/abc-123?lod=2`

---

#### GET /bus/log

Query the event log with filters. Returns events in chronological order by default.

**Query params:**

| Param | Type | Default | Description |
|-------|------|---------|-------------|
| `since` | datetime | none | Events after this time |
| `until` | datetime | none | Events before this time |
| `source` | string | none | Filter by source (e.g. `watcher`, `human`) |
| `type` | string | none | Filter by type (e.g. `assessment`, `message`) |
| `priority` | string | none | Filter by priority (`routine`, `notable`, `urgent`) |
| `lod` | int (0-3) | 0 | Level of detail for returned events |
| `limit` | int (1-1000) | 100 | Max events to return |
| `order` | `asc` or `desc` | `asc` | Sort direction by timestamp |

**Returns:** Array of events.

**Agent use cases:**
- "Show me the last 5 watcher assessments": `GET /bus/log?source=watcher&type=assessment&order=desc&limit=5`
- "What happened in the last hour?": `GET /bus/log?since=2026-03-01T14:00:00Z&lod=1`
- "Show me all urgent events today": `GET /bus/log?since=2026-03-01T00:00:00Z&priority=urgent`

---

#### GET /bus/search

Search event content by keyword. Searches the LOD 0 summary text (and optionally LOD 1 structured data). Returns newest matches first by default.

**Query params:**

| Param | Type | Default | Description |
|-------|------|---------|-------------|
| `q` | string (1-200 chars) | **required** | Search keyword(s). Case-insensitive substring match. |
| `search_lod1` | bool | false | Also search LOD 1 JSON (serialized text match) |
| `since` | datetime | none | Events after this time |
| `until` | datetime | none | Events before this time |
| `source` | string | none | Filter by source |
| `type` | string | none | Filter by type |
| `priority` | string | none | Filter by priority |
| `lod` | int (0-3) | 0 | Level of detail for returned events |
| `limit` | int (1-500) | 50 | Max events to return |
| `order` | `asc` or `desc` | `desc` | Sort direction (newest first by default) |

**Returns:** Array of events matching the search.

**Agent use cases:**
- "When did we talk about dinner?": `GET /bus/search?q=dinner&source=human`
- "Find GPU-related alerts": `GET /bus/search?q=gpu&source=watcher&lod=1`
- "What did the human say about the cat?": `GET /bus/search?q=cat&source=human`
- "Motion spikes today": `GET /bus/search?q=motion&since=2026-03-01T00:00:00Z`
- "Search structured data for temperature": `GET /bus/search?q=temperature&search_lod1=true`

---

#### GET /bus/chain/{event_id}

Walk the causal chain for an event. Follows `parent_id` links upward to the root, then includes direct children. Returns events in root-to-leaf order at LOD 1.

**Returns:** Array of events forming the causal chain, or 404.

**Agent use case:** "Show me the full conversation thread for this response" -- follow the chain from a response back to the human message that triggered it and any related events (recall queries, etc.).

---

#### GET /bus/context/{event_id}

Get temporal context around an event -- all events within a time window centered on the target event.

**Query params:**

| Param | Type | Default | Description |
|-------|------|---------|-------------|
| `window` | int (10-3600) | 300 | Window size in seconds (before and after) |

**Returns:** Array of events at LOD 0, sorted chronologically.

**Agent use case:** "What else was happening around the time of this alert?" -- see the surrounding activity for any event.

---

### Context Assembly

#### GET /bus/summary

Get a gap summary of events since a given time. This is the primary way to understand what happened while you were asleep.

**Query params:**

| Param | Type | Default | Description |
|-------|------|---------|-------------|
| `since` | datetime | epoch | Summarize events after this time |

**Returns:**

```json
{
  "since": "2026-03-01T12:00:00Z",
  "until": "2026-03-01T14:30:00Z",
  "elapsed_seconds": 9000,
  "total_events": 142,
  "by_source": {"sensor": 120, "watcher": 5, "human": 2, ...},
  "by_type": {"sensor_reading": 120, "assessment": 5, "message": 2, ...},
  "notable_events": [
    {"id": "abc-123", "timestamp": "...", "source": "watcher", "type": "assessment", "summary": "Motion spike detected: 85%"}
  ],
  "current_sensor": {"motion": 12, "person_detected": true, ...}
}
```

**Agent use case:** Called automatically at every wake-up as part of context assembly. Use `since=<your last response timestamp>` to see only what's new.

---

#### GET /bus/current

Get the latest sensor reading.

**Query params:**

| Param | Type | Default | Description |
|-------|------|---------|-------------|
| `lod` | int (0-3) | 1 | Level of detail |

**Returns:** The most recent `sensor_reading` event, or `{"status": "no_sensor_data"}`.

**Agent use case:** "What's happening right now?" -- check current motion level, person presence, system metrics.

---

#### GET /bus/chat

Get recent conversation history as human-message + agent-response pairs.

**Query params:**

| Param | Type | Default | Description |
|-------|------|---------|-------------|
| `last` | int (1-100) | 10 | Number of conversation pairs to return |

**Returns:** Array of chat pairs:

```json
[
  {
    "human_event": {"id": "...", "timestamp": "...", "source": "human", "type": "message", "data": "Hey, what's up?"},
    "response_event": {"id": "...", "timestamp": "...", "source": "prime_agent", "type": "response", "data": "All quiet..."},
    "inline_events": []
  }
]
```

`inline_events` contains any recall queries or other events that occurred between the human message and the agent response.

**Agent use case:** Called automatically at every wake-up. This is your conversational memory -- the last N exchanges with the human.

---

#### POST /bus/agent-context

All-in-one context assembly endpoint. Optionally publishes a human message, then returns the complete context package for an agent wake-up.

**Body (JSON):**

```json
{
  "message": "Hey, how's everything?",
  "source": "dashboard",
  "type": "chat_message",
  "priority": "routine",
  "event_id": null,
  "memory_query": null,
  "chat_last": 10,
  "memory_limit": 10
}
```

| Field | Type | Default | Description |
|-------|------|---------|-------------|
| `message` | string or null | null | Human message to publish (if `type` is `chat_message`) |
| `source` | string | `"dashboard"` | Where the message came from |
| `type` | string | `"chat_message"` | Trigger type. `chat_message` publishes to bus; other types (e.g. `watcher_alert`) don't re-publish |
| `priority` | string | `"routine"` | Priority level |
| `event_id` | string or null | null | Pre-existing event ID (for non-chat triggers) |
| `memory_query` | string or null | null | Custom query for memory search (defaults to message text) |
| `chat_last` | int (1-100) | 10 | Number of chat pairs to include |
| `memory_limit` | int (1-20) | 10 | Max memories to retrieve |

**Returns:**

```json
{
  "human_event_id": "abc-123",
  "type": "chat_message",
  "message": "Hey, how's everything?",
  "priority": "routine",
  "system_prompt": null,
  "current": {"motion": 5, "person_detected": false, ...},
  "chat": [...],
  "summary": {"total_events": 42, "notable_events": [...], ...},
  "tasks": [...],
  "memories": [...]
}
```

For non-chat triggers (e.g. watcher alerts), the `system_prompt` field contains a system message indicating this was not spoken by the human.

**Agent use case:** This is the primary entry point for n8n to build agent context. One call returns everything needed for a wake-up.

---

### Scheduling

#### POST /scheduler/task

Create a scheduled task (self-scheduled wake-up).

**Body (JSON):**

```json
{
  "wake_at": "2026-03-01T18:00:00Z",
  "reason": "Check if Bucket is home from work",
  "context": {"check": "person_presence"},
  "priority": "routine",
  "created_by": "prime_agent"
}
```

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `wake_at` | datetime | one of wake_at/wake_in | Absolute wake time (UTC) |
| `wake_in_minutes` | int | one of wake_at/wake_in | Relative wake time from now |
| `reason` | string | yes | Why you're scheduling this |
| `context` | object | no | Arbitrary data to include when the task fires |
| `priority` | string | no | `routine`, `notable`, or `urgent` |
| `recurrence` | string | no | `"daily"`, `"hourly"`, etc. for recurring tasks |
| `cron` | string | no | Cron expression for complex schedules |
| `created_by` | string | no | Who created this (default: `"api"`) |
| `expires_in_minutes` | int | no | Auto-cancel if not fired within this window |
| `ignore_quiet_hours` | bool | no | Fire even during quiet hours |

**Returns:** The created task with its `task_id`.

**Agent use cases:**
- "Remind me to check in 30 minutes": `{"wake_in_minutes": 30, "reason": "Check-in reminder", "created_by": "prime_agent"}`
- "Wake me at 6 PM": `{"wake_at": "2026-03-01T22:00:00Z", "reason": "Evening check", "created_by": "prime_agent"}`
- "Daily briefing at 8 AM": `{"wake_at": "2026-03-02T12:00:00Z", "reason": "Daily briefing", "recurrence": "daily", "created_by": "prime_agent"}`

---

#### GET /scheduler/tasks

List all pending scheduled tasks.

**Returns:** Array of task objects.

**Agent use case:** "What do I have scheduled?" -- review your upcoming wake-ups and reminders. This is also included in the context assembly.

---

#### GET /scheduler/task/{task_id}

Get a single scheduled task by ID.

**Returns:** Task object, or 404.

---

#### PUT /scheduler/task/{task_id}

Update a pending task. Send a JSON body with the fields to change.

**Body (JSON):** Partial update -- only include fields you want to change.

```json
{
  "reason": "Updated reason",
  "wake_at": "2026-03-01T20:00:00Z"
}
```

**Returns:** Updated task object, or 404 if not found/not pending.

**Agent use case:** "Push my evening check back to 8 PM" -- update the wake time on an existing task.

---

#### DELETE /scheduler/task/{task_id}

Cancel a pending task.

**Returns:** `{"status": "cancelled", "task_id": "..."}`, or 404.

**Agent use case:** "Cancel my evening check" -- remove a scheduled wake-up that's no longer needed.

---

#### GET /scheduler/heartbeat

Get heartbeat configuration.

**Returns:**

```json
{
  "interval_minutes": 15,
  "enabled": true
}
```

---

#### PUT /scheduler/heartbeat

Update heartbeat configuration.

**Body (JSON):**

```json
{
  "interval_minutes": 30,
  "enabled": true
}
```

**Agent use case:** "Check in less often" -- increase the heartbeat interval. "Stop periodic check-ins" -- set `enabled: false`.

---

### Memory (Vector Store)

#### GET /memory/search

Search long-term memories (Qdrant vector store).

**Query params:**

| Param | Type | Default | Description |
|-------|------|---------|-------------|
| `q` | string | **required** | Search query text (semantic similarity) |
| `limit` | int (1-20) | 5 | Max results |
| `threshold` | float (0.0-1.0) | 0.0 | Minimum similarity score |

**Returns:** Array of memory objects with relevance scores.

**Agent use case:** "Do I remember anything about Bucket's work schedule?" -- semantic search over long-term memories.

---

#### GET /memory/status

Check if the memory system is available.

**Returns:**

```json
{
  "available": true,
  "collection": "majordomo_memories"
}
```

---

### LLM Gateway

#### GET /llm/costs

View LLM API costs for a time period.

**Query params:**

| Param | Type | Default | Description |
|-------|------|---------|-------------|
| `period` | `hour`, `day`, or `week` | `day` | Time period to summarize |

**Returns:** Cost breakdown with total calls, tokens, and dollars, grouped by purpose.

**Agent use case:** "How much have I spent on API calls today?" -- monitor your own costs.

---

#### GET /llm/budget

Get current budget limits.

**Returns:**

```json
{
  "max_tokens_per_call": 500,
  "max_tokens_per_hour": 50000,
  "max_tokens_per_day": 500000,
  "max_cost_per_day": 5.00
}
```

---

#### PUT /llm/budget

Update budget limits.

**Body:** Same shape as the GET response.

---

#### GET /llm/config

Get LLM gateway configuration.

**Returns:**

```json
{
  "model": "claude-haiku-4-5-20251001",
  "dry_run": false,
  "rate_limit_per_minute": 5,
  "queue_max_depth": 20,
  "timeout_seconds": 30
}
```

---

#### PUT /llm/config

Update LLM gateway configuration.

**Body:** Same shape as the GET response.

---

#### GET /llm/circuit-breaker

Check the circuit breaker state for the LLM API.

**Returns:**

```json
{
  "state": "CLOSED",
  "failure_count": 0
}
```

States: `CLOSED` (normal), `OPEN` (failing, calls blocked), `HALF_OPEN` (testing recovery).

**Agent use case:** "Is the LLM API healthy?" -- check before doing something that relies on Haiku calls.

---

### System

#### GET /health

Health check for the bus service.

**Returns:**

```json
{
  "status": "ok",
  "uptime_seconds": 3600.5,
  "event_count": 1542,
  "last_event_timestamp": "2026-03-01T14:30:00Z",
  "watcher_enabled": true,
  "circuit_breaker_state": "CLOSED",
  "db_size_bytes": 2048000
}
```

---

### Configuration

These endpoints manage runtime-mutable settings. They are primarily for ops, not for the agent, but are listed here for completeness.

#### GET/PUT /config/memory

Memory curator settings: importance thresholds, decay factor, max memories per exchange, enabled flag.

#### GET/PUT /config/webhooks

Webhook URLs for agent wake and Haiku assessment triggers.

#### GET/PUT /config/telegram_ops

Telegram ops channel settings: bot token, channel IDs, per-trigger notification levels.

#### GET/PUT /config/subscribers

LOD level overrides per subscriber per event type.

#### GET/PUT /watcher/config

Watcher threshold configuration: motion threshold, cooldowns, GPU temp limits, etc.

---

## n8n Integration Notes

### Networking

From inside the Docker network (`n8n_default`), the bus is reachable at `http://bus:8300`. All agent tools in n8n should use this as the base URL.

### Implementing Agent Tools

Each endpoint above can be exposed as an HTTP Request Tool on the n8n AI Agent node. The tool description should tell the LLM when and why to use it.

**Pattern for each tool:**

1. Add an **HTTP Request** node
2. Set method and URL (e.g. `GET http://bus:8300/bus/search`)
3. Configure query parameters or JSON body
4. Connect to the agent node's **Tool** input
5. Set the tool name and description

### Recommended Agent Tools (Priority Order)

These are the most useful endpoints to expose as agent tools:

| Tool Name | Endpoint | Agent Description |
|-----------|----------|-------------------|
| `search_events` | `GET /bus/search` | Search the event log by keyword. Use when looking for specific topics, past conversations, or events mentioning something. |
| `get_event_detail` | `GET /bus/event/{id}` | Get full details of a specific event at a higher LOD level. Use after seeing an interesting event in a summary or search. |
| `query_event_log` | `GET /bus/log` | Query events with filters (source, type, time range, priority). Use for structured queries like "last 5 watcher alerts". |
| `schedule_task` | `POST /scheduler/task` | Schedule a future wake-up. Use to set reminders, recurring check-ins, or delayed follow-ups. |
| `list_scheduled_tasks` | `GET /scheduler/tasks` | See all pending scheduled tasks. Use to review what's coming up. |
| `cancel_task` | `DELETE /scheduler/task/{id}` | Cancel a scheduled task. Use when a reminder is no longer needed. |
| `publish_event` | `POST /bus/event` | Publish an observation, question, task, or reflection to the event log. Use to record things you notice. |
| `search_memories` | `GET /memory/search` | Search long-term memories by semantic similarity. Use to recall past knowledge. |
| `get_causal_chain` | `GET /bus/chain/{id}` | Follow the causal chain for an event. Use to see the full thread of a conversation or alert. |
| `get_temporal_context` | `GET /bus/context/{id}` | See what was happening around the time of a specific event. Use to understand the context of an alert. |
| `check_llm_costs` | `GET /llm/costs` | Check your API spending. Use to be cost-conscious. |
| `check_health` | `GET /health` | Check bus health and basic stats. |

### Context Assembly (Automatic)

These endpoints are called automatically by the n8n workflow at every agent wake-up and do NOT need to be exposed as agent tools:

- `POST /bus/agent-context` -- the all-in-one context builder
- `GET /bus/chat` -- included in agent-context
- `GET /bus/summary` -- included in agent-context
- `GET /bus/current` -- included in agent-context

### Event Publishing Patterns

When publishing events as the agent, use these conventions:

```
source: "prime_agent"
type: "observation"  -- something you noticed
type: "question"     -- something you want to investigate
type: "task"         -- a reminder or to-do
type: "reflection"   -- metacognitive note
type: "recall_query" -- when searching memories (auto-logged)
```

LOD 0 should always be a concise, human-readable summary string (under 100 chars).

LOD 1 should be a structured JSON object with the key details.
