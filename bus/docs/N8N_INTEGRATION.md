# n8n Integration

How the Majordomo Event Bus integrates with n8n for agent orchestration.

## Overview

n8n hosts the Sonnet-based **Introspective Agent** — the "brain" of the system. The bus is the "nervous system" that feeds it context and records its outputs. The division:

| Responsibility | Owner |
|---------------|-------|
| Event storage, querying, search | Bus |
| Sensor threshold monitoring | Bus (Watcher) |
| Memory formation decisions | Bus (Memory Curator via Haiku) |
| Heartbeat + scheduling | Bus (Scheduler) |
| Chat history persistence | Bus (ChatStore) |
| Agent orchestration (Sonnet) | n8n |
| Agent tool execution | n8n (HTTP Request Tools → Bus API) |
| Telegram message routing | n8n |
| Memory recall (Qdrant search) | n8n (Recall Memory tool) |

## Workflow: Majordomo Alpha 0.03

**Workflow ID:** `RroISYhLxT3GTFOW`
**Status:** Active
**Nodes:** 26 (9 main pipeline + 4 AI sub-nodes + 12 HTTP tool nodes + 1 sticky note)

### Main Pipeline

```
Webhook ──> Extract Input ──> Fetch Bus Context ──> Build Agent Prompt
                                                          │
                                                    Introspective Agent
                                                    (Sonnet 4.5)
                                                          │
                                                    Prep Response ──> Publish to Bus ──> Format ──> Respond
```

### Pipeline Stages

| # | Node | Type | Purpose |
|---|------|------|---------|
| 1 | **Webhook** | Trigger | Receives POST from bus (watcher/scheduler) or dashboard |
| 2 | **Extract Input** | Code | Extracts message, event_id, type from webhook payload |
| 3 | **Fetch Bus Context** | HTTP Request | `POST http://host.docker.internal:8300/bus/agent-context` — gets sensor state, chat history, summary, tasks, memories |
| 4 | **Build Agent Prompt** | Code | Assembles system prompt + context into agent input |
| 5 | **Introspective Agent** | AI Agent | Calls Sonnet with context, uses tools as needed |
| 6 | **Prep Response** | Code | Formats agent output for bus publication |
| 7 | **Publish Response to Bus** | HTTP Request | `POST http://host.docker.internal:8300/bus/event` with `source=prime_agent, type=response` |
| 8 | **Format Webhook Response** | Code | Prepares response for the original webhook caller |
| 9 | **Respond to Webhook** | Respond | Returns response to the webhook trigger |

### AI Sub-Nodes

| Node | Type | Connection | Purpose |
|------|------|------------|---------|
| **Chat Model** | Anthropic | `ai_languageModel` | Sonnet 4.5 for agent reasoning |
| **Postgres Chat Memory** | Memory | `ai_memory` | n8n conversation buffer (supplementary) |
| **Recall Memory** | Qdrant Vector Store | `ai_tool` | Semantic search of long-term memories |
| **Ollama Embeddings** | Embedding | `ai_embedding` → Recall Memory | nomic-embed-text for query embeddings |

## Agent Tools (13 Total)

All HTTP Request Tool nodes connect to the Introspective Agent via `ai_tool` connections. They use `http://host.docker.internal:8300` as the base URL.

### Event Query Tools

| Tool | Method | Endpoint | Purpose |
|------|--------|----------|---------|
| **Search Events** | GET | `/bus/search?q={query}` | Keyword search over event content |
| **Get Event Detail** | GET | `/bus/event/{event_id}?lod={lod}` | Drill into a specific event at higher LOD |
| **Query Event Log** | GET | `/bus/log?since=...&source=...` | Filter events by time, source, type, priority |

### Event Publishing

| Tool | Method | Endpoint | Purpose |
|------|--------|----------|---------|
| **Publish Event** | POST | `/bus/event` | Publish observations, questions, tasks, reflections |

Pre-filled fields: `source=prime_agent`, `created_by=prime_agent`

### Scheduling Tools

| Tool | Method | Endpoint | Purpose |
|------|--------|----------|---------|
| **Schedule Task** | POST | `/scheduler/task` | Create a future wake-up |
| **List Scheduled Tasks** | GET | `/scheduler/tasks` | View all pending tasks |
| **Update Task** | PUT | `/scheduler/task/{task_id}` | Modify a pending task |
| **Cancel Task** | DELETE | `/scheduler/task/{task_id}` | Cancel a pending task |

### Investigation Tools

| Tool | Method | Endpoint | Purpose |
|------|--------|----------|---------|
| **Get Causal Chain** | GET | `/bus/chain/{event_id}` | Trace cause-effect chain |
| **Get Temporal Context** | GET | `/bus/context/{event_id}?window={seconds}` | See what else happened around an event |

### System Tools

| Tool | Method | Endpoint | Purpose |
|------|--------|----------|---------|
| **Check LLM Costs** | GET | `/llm/costs?period={period}` | View Haiku spending |
| **Check Health** | GET | `/health` | Check bus service status |
| **Recall Memory** | _(Qdrant)_ | Vector search | Semantic search of long-term memories |

## The Agent Context Endpoint

`POST /bus/agent-context` is the single endpoint n8n calls to get everything the agent needs:

### Request
```json
{
  "message": "Hello, how are you?",
  "source": "dashboard",
  "type": "chat_message",
  "priority": "routine",
  "memory_query": "hello greeting",
  "chat_last": 10,
  "memory_limit": 10
}
```

### Response
```json
{
  "human_event_id": "abc-123",
  "type": "chat_message",
  "message": "Hello, how are you?",
  "priority": "routine",
  "system_prompt": null,
  "current": {
    "id": "...", "timestamp": "...",
    "data": {"motion": 0.0, "person_count": 1, "face_identity": "bucket", ...}
  },
  "chat": [
    {"human_event": {...}, "response_event": {...}, "inline_events": [...]}
  ],
  "summary": {
    "since": "2000-01-01T00:00:00Z",
    "total_events": 3508,
    "by_source": {"sensor": 3000, "watcher": 50, ...},
    "notable_events": [...]
  },
  "tasks": [
    {"task_id": "...", "reason": "Morning briefing", "wake_at": "..."}
  ],
  "memories": [
    {"id": 123, "score": 0.85, "content": "User prefers coffee at 8am", "metadata": {...}}
  ]
}
```

### Behavior by Type

- **`chat_message`** — Publishes a human message event, then returns context. This is the normal chat flow.
- **`watcher_alert`** — Does NOT re-publish (the watcher already published the assessment). Returns context with `system_prompt` explaining this was an automated trigger.
- **`scheduled_wake`** — Same as watcher_alert: doesn't re-publish, includes system_prompt.

The `system_prompt` field is only set for non-chat triggers. It tells the agent: "This was triggered automatically by the bus, NOT spoken by the user."

## Webhook Integration

### Bus → n8n (Outbound Webhooks)

The bus fires webhooks to n8n when the agent should wake:

**Agent Wake Webhook:**
```json
POST {webhook_agent_wake_url}
{
  "event_id": "abc-123",
  "summary": "Motion spike 18.2, 8.7x baseline",
  "priority": "notable"
}
```

Triggered by:
- Watcher assessment with `trigger_wake: true`
- Scheduler task reaching its `wake_at` time

**Configuration:**
```bash
# Via environment variable
WEBHOOK_AGENT_WAKE_URL=http://n8n:5678/webhook/majordomo-wake

# Via REST (runtime)
curl -X PUT http://localhost:8300/config/webhooks \
  -H "Content-Type: application/json" \
  -d '{"agent_wake_url": "http://n8n:5678/webhook/majordomo-wake"}'
```

### Dashboard → n8n (Via Bus)

The dashboard doesn't talk to n8n directly. It calls:
```
POST http://localhost:8300/bus/agent-context
  → Bus publishes human event
  → Bus fires webhook to n8n
  → n8n runs agent workflow
  → n8n publishes response to bus
  → Dashboard polls for response
```

## Credentials

These credentials are configured in n8n and referenced by workflow nodes:

| Credential | n8n ID | Used By |
|-----------|--------|---------|
| Anthropic API | `1Mj2DEnpWPLomrhk` | Chat Model (Sonnet) |
| Postgres | `RGF1uSTxAp6501c2` | Postgres Chat Memory |
| Qdrant | `a0wcFBa28VNAm78a` | Recall Memory |
| Ollama | `lP9PCa6qRaeXmRZr` | Ollama Embeddings |

## Data Flow: Complete Message Cycle

```
1. User types "What's happening?" in dashboard
2. Dashboard: POST /bus/agent-context {message: "What's happening?"}
3. Bus: publishes human event (source=human, type=message)
4. Bus: gathers context (sensor, chat, summary, tasks, memories)
5. Bus: returns context to dashboard
6. Dashboard: fires webhook to n8n with event_id
7. n8n Webhook: receives trigger
8. n8n Extract Input: parses event_id and message
9. n8n Fetch Bus Context: POST /bus/agent-context (without message, just context)
10. n8n Build Agent Prompt: assembles system prompt + context
11. n8n Agent: Sonnet processes with tools available
    - Agent might call: Search Events, Get Event Detail, Recall Memory, etc.
12. n8n Prep Response: formats output
13. n8n Publish Response: POST /bus/event (source=prime_agent, type=response, parent_id=human_event_id)
14. Bus: stores response event
15. Bus: Memory Curator evaluates the conversation
16. Bus: publishes memory_decision event
17. Bus: Telegram notifier sends to ops channel (if configured)
18. n8n Format: prepares webhook response
19. n8n Respond: returns response to original webhook caller
```

## Tool Node Configuration Pattern

All HTTP Request Tool nodes follow this pattern:

```
Node type: @n8n/n8n-nodes-langchain.toolHttpRequest
Type version: 1.1
Connection: ai_tool → Introspective Agent

Parameters:
  toolDescription: "<what this tool does, when to use it>"
  method: GET|POST|PUT|DELETE
  url: "http://host.docker.internal:8300/endpoint/{path_param}"
  optimizeResponse: true
  responseType: "json"

For GET with query params:
  sendQuery: true
  specifyQuery: "keypair"
  parametersQuery: [
    {name: "q", valueProvider: "modelRequired"},
    {name: "limit", valueProvider: "modelOptional"}
  ]

For POST with body:
  sendBody: true
  specifyBody: "keypair"
  parametersBody: [
    {name: "reason", valueProvider: "modelRequired"},
    {name: "source", valueProvider: "fieldValue", value: "prime_agent"}
  ]

For URL path params:
  placeholderDefinitions: [
    {name: "event_id", description: "The event UUID", type: "string"}
  ]
```

`optimizeResponse: true` with `responseType: "json"` reduces token consumption by having n8n summarize the response before passing it to the agent.

## Adding New Tools

To add a new bus endpoint as an agent tool:

1. Add the endpoint to the bus (route + store method)
2. Create a new `toolHttpRequest` node in n8n
3. Connect it to the Introspective Agent via `ai_tool`
4. Set `toolDescription` to explain when the agent should use it
5. Configure parameters with `modelRequired`/`modelOptional`/`fieldValue` as appropriate
6. Enable `optimizeResponse` for token efficiency
7. Update the workflow via n8n UI or MCP tools
