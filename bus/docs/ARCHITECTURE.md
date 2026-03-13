# Architecture

## System Overview

Majordomo is a home agent platform with four main components running on a single Windows machine with an NVIDIA 4090:

```
┌─────────────────────────────────────────────────────────────────┐
│                        Windows Host                             │
│                                                                 │
│  ┌──────────────┐    ┌──────────────────────────────────────┐   │
│  │ Sensor Server │    │          Docker (n8n_default)        │   │
│  │  (native)     │    │                                      │   │
│  │  port 8485    │    │  ┌─────────┐  ┌────────┐  ┌──────┐  │   │
│  │               │    │  │  Bus    │  │  n8n   │  │Qdrant│  │   │
│  │  CV + system  │───>│  │  :8300  │<>│  :5678 │  │:6333 │  │   │
│  │  metrics      │    │  │         │  │        │  │      │  │   │
│  │               │    │  │ SQLite  │  │Sonnet  │  │Vector│  │   │
│  └──────────────┘    │  │ WAL     │  │Agent   │  │Store │  │   │
│                       │  └────┬────┘  └───┬────┘  └──────┘  │   │
│  ┌──────────────┐    │       │            │                  │   │
│  │   Browser     │    │  ┌───┴────┐  ┌───┴──────┐           │   │
│  │  Dashboard    │    │  │Ollama  │  │ Postgres │           │   │
│  │  /dashboard/  │    │  │:11434  │  │  :5432   │           │   │
│  └──────────────┘    │  │Embeds  │  │ n8n data │           │   │
│                       │  └────────┘  └──────────┘           │   │
│  ┌──────────────┐    │                                      │   │
│  │  Telegram     │    └──────────────────────────────────────┘   │
│  │  (external)   │                                              │
│  └──────────────┘                                               │
└─────────────────────────────────────────────────────────────────┘
```

### Component Roles

| Component | Runs | Role |
|-----------|------|------|
| **Bus** | Docker container `bus` | Event store, watcher, memory curator, scheduler, all REST APIs |
| **Sensor Server** | Native Python on host | Computer vision (YOLO), face recognition, system metrics. Pushes to bus every 200ms-1s |
| **n8n** | Docker container `n8n` | Workflow orchestration. Hosts the Sonnet-based prime agent. Queries bus for context |
| **Qdrant** | Docker container `qdrant` | Vector database for long-term agent memories |
| **Ollama** | Docker container `ollama` | Local embedding model (nomic-embed-text) for memory vectors |
| **Postgres** | Docker container `postgres` | n8n's internal database (not used by bus) |

## Data Flow

### 1. Sensor Pipeline

```
Sensor Server                    Bus                           n8n
     │                            │                             │
     │──POST /bus/event──────────>│                             │
     │  source=sensor             │── Watcher evaluates ──┐    │
     │  type=sensor_reading       │                       │    │
     │  lod_0="Motion 7.8..."     │<── Assessment event ──┘    │
     │  lod_1={motion, person...} │                             │
     │  lod_2={full detection}    │── if trigger_wake ──────────>│ webhook
     │                            │                             │── Query /bus/agent-context
     │                            │<────────────────────────────│
     │                            │── Return context ──────────>│
     │                            │                             │── Call Sonnet
     │                            │<── POST response event ─────│
     │                            │── Memory Curator evaluates  │
     │                            │── Memory decision event     │
```

### 2. Chat Pipeline

```
Dashboard/Telegram               Bus                           n8n
     │                            │                             │
     │──POST /bus/agent-context──>│                             │
     │  message="Hello"           │── Publish human event       │
     │                            │── Gather context            │
     │<── Return context ─────────│                             │
     │                            │                             │
     │──POST webhook to n8n ──────│──────────────────────────> │
     │                            │                             │── Build prompt
     │                            │                             │── Call Sonnet
     │                            │<── POST /bus/event ─────────│
     │                            │   source=prime_agent        │
     │                            │   type=response             │
     │                            │── Memory Curator evaluates  │
     │                            │── Telegram notify (if conf) │
```

### 3. Heartbeat Pipeline

```
Scheduler (internal)             Bus                           n8n
     │                            │                             │
     │── every 15 min ──────────>│                             │
     │   pulse event              │── Publish pulse event       │
     │                            │── Telegram (log_only)       │
     │                            │                             │
     │── check due tasks ────────>│                             │
     │   every 10 seconds         │                             │
     │                            │── if task is due:           │
     │                            │   publish scheduled_wake    │
     │                            │   fire webhook ────────────>│
```

## Event Model

### The LOD System (Level of Detail)

Every event stores its data at up to 4 levels of detail. Consumers request the level they need, trading tokens for depth:

| LOD | Content | Retention | Typical Size |
|-----|---------|-----------|-------------|
| **0** | One-line summary string | Indefinite | ~100 chars |
| **1** | Structured JSON context | 30 days | ~500 bytes |
| **2** | Full detail JSON | 7 days | ~2-5 KB |
| **3** | Raw data JSON | 24 hours | Variable |

**Example — Sensor Reading:**
```
LOD 0: "[face] Motion 7.8, 1 person (bucket), 141 lux, GPU 43C"
LOD 1: {"motion": 7.8, "person_count": 1, "face_identity": "bucket",
         "brightness": 141, "gpu_temp": 43, "gpu_util": 12}
LOD 2: {"detections": [...], "confidences": [...], "tracking_ids": [...],
         "scene_description": "...", "weather": {...}, "system": {...}}
LOD 3: <raw sensor server JSON payload>
```

**Example — Watcher Assessment:**
```
LOD 0: "Motion spike 18.2, 8.7x baseline"
LOD 1: {"trigger": "motion_threshold", "motion": 18.2, "threshold": 15.0,
         "baseline": 2.1, "multiplier": 8.7, "trigger_wake": true}
LOD 2: {"trigger_data": {...}, "sensor_event_id": "abc-123",
         "sensor_lod1": {...}}
```

### Event Sources and Types

**Sources** (who produced the event):

| Source | Description |
|--------|------------|
| `sensor` | Computer vision + system metrics server |
| `human` | The user (Bucket), via chat or Telegram |
| `prime_agent` | The Sonnet-based introspective agent |
| `watcher` | Rule-based threshold checker |
| `memory_curator` | Memory evaluation subsystem |
| `heartbeat` | Periodic pulse generator |
| `scheduler` | Scheduled task system |
| `llm_gateway` | Haiku API call tracking |

**Types** (what kind of event):

| Type | Typical Source | Description |
|------|---------------|-------------|
| `sensor_reading` | sensor | Raw sensor data at all LODs |
| `message` | human | User's chat message |
| `response` | prime_agent | Agent's reply to a message |
| `assessment` | watcher | Triggered by threshold crossing |
| `memory_decision` | memory_curator | Store/skip decision with reasoning |
| `pulse` | heartbeat | Periodic status summary |
| `scheduled_wake` | scheduler | Task firing event |
| `llm_call` | llm_gateway | Haiku API call log |
| `observation` | prime_agent | Agent notices something |
| `question` | prime_agent | Agent wants to ask something |
| `task` | prime_agent | Agent creates a TODO |
| `reflection` | prime_agent | Agent meta-cognition |
| `recall_query` | prime_agent | Memory search log |

### Conversation Threading

Events link via `parent_id` to form causal chains:

```
sensor_reading (id: "aaa")
  └── assessment (id: "bbb", parent_id: "aaa")      # watcher triggered
        └── scheduled_wake (id: "ccc", parent_id: "bbb")  # if via scheduler

message (id: "ddd")                                  # human message
  ├── response (id: "eee", parent_id: "ddd")         # agent reply
  │     └── memory_decision (id: "fff", parent_id: "eee")  # curator evaluated
  └── recall_query (id: "ggg", parent_id: "ddd")     # agent searched memory
```

The chain endpoint (`GET /bus/chain/{id}`) walks these links in both directions.

## Database Schema

SQLite with WAL mode. Four tables:

### `events` — The event log

```sql
CREATE TABLE events (
    id            TEXT PRIMARY KEY,     -- UUID
    timestamp     TEXT NOT NULL,        -- ISO-8601
    source        TEXT NOT NULL,        -- EventSource enum
    type          TEXT NOT NULL,        -- EventType enum
    parent_id     TEXT,                 -- Causal parent link
    priority      TEXT DEFAULT 'routine',
    snapshot_url  TEXT,                 -- Optional camera snapshot URL
    lod_0         TEXT DEFAULT '',      -- Summary string
    lod_1         TEXT,                 -- JSON structured context
    lod_2         TEXT,                 -- JSON full detail
    lod_3         TEXT                  -- JSON raw data
);
-- Indexes on: timestamp, source, type, parent_id, (source,type), priority
```

### `scheduler_tasks` — Scheduled wake-ups

```sql
CREATE TABLE scheduler_tasks (
    task_id     TEXT PRIMARY KEY,
    wake_at     TEXT NOT NULL,          -- When to fire
    reason      TEXT NOT NULL,          -- Why
    context     TEXT,                   -- JSON context for the wake
    priority    TEXT DEFAULT 'routine',
    recurrence  TEXT,                   -- "daily", "hourly", etc.
    cron        TEXT,                   -- Cron expression
    created_by  TEXT DEFAULT 'api',     -- Who created it
    expires_at  TEXT,                   -- Auto-cancel after this time
    status      TEXT DEFAULT 'pending', -- pending/fired/cancelled/expired
    created_at  TEXT NOT NULL
);
```

### `config` — Runtime-mutable settings

```sql
CREATE TABLE config (
    key   TEXT PRIMARY KEY,
    value TEXT               -- JSON-serialized value
);
```

Config keys: `memory`, `webhooks`, `telegram_ops`, `subscribers`

### `llm_cost_log` — Haiku API cost tracking

```sql
CREATE TABLE llm_cost_log (
    call_id           TEXT PRIMARY KEY,
    timestamp         TEXT NOT NULL,
    purpose           TEXT NOT NULL,      -- "memory_curator", etc.
    model             TEXT NOT NULL,
    prompt_tokens     INTEGER DEFAULT 0,
    completion_tokens INTEGER DEFAULT 0,
    cost_dollars      REAL DEFAULT 0.0,
    latency_ms        REAL DEFAULT 0.0,
    success           INTEGER DEFAULT 1
);
```

## Internal Pub/Sub

The bus uses an in-process subscriber pattern (no message queue needed for single-process):

```python
# EventStore holds a list of async callbacks
event_store.subscribe(watcher._on_event)
event_store.subscribe(telegram.on_event)
event_store.subscribe(curator._on_event)

# Every publish() call notifies all subscribers synchronously
async def publish(self, create: EventCreate) -> Event:
    # 1. Insert into SQLite
    # 2. Call each subscriber in order
    for sub in self._subscribers:
        await sub(event)
    return event
```

Subscriber registration happens in the lifespan handler (`main.py`):

| Subscriber | Listens For | Action |
|------------|------------|--------|
| **Watcher** | `source=sensor` events | Evaluate triggers, publish assessments, fire webhooks |
| **Memory Curator** | `source=prime_agent, type=response` events | Evaluate for memory storage |
| **Telegram** | All events matching per-trigger config | Send to ops channel/main chat |

## Configuration System

Two-layer config:

1. **Environment variables** (immutable at runtime) — loaded by `Settings` via pydantic-settings. Set via `.env` file or Docker environment.

2. **SQLite config table** (mutable via REST) — runtime-tunable settings like watcher thresholds, memory formation parameters, webhook URLs, Telegram routing.

```
Env vars (.env)                  SQLite config table
─────────────────               ─────────────────────
ANTHROPIC_API_KEY               memory.base_importance_threshold
DB_PATH                         memory.decay_factor
LLM_MODEL                      webhooks.agent_wake_url
OLLAMA_URL                      telegram_ops.per_trigger
WATCHER_ENABLED                 subscribers.prime_agent.default_lod
...                             ...

Read at startup                 Read/write via REST at runtime
```

## Startup Sequence

The `lifespan()` async context manager in `main.py` initializes everything in order:

```
1. Connect SQLite (WAL mode, foreign keys, busy_timeout=5s)
2. Apply schema.sql (CREATE IF NOT EXISTS)
3. Run migrations (add columns to existing DBs)
4. Init ConfigStore, seed defaults if first run
5. Init EventStore, ChatStore
6. Init WebhookNotifier, TelegramNotifier
7. Init LLM Gateway (CircuitBreaker → RateLimiter → BudgetTracker → CostLogger → Gateway)
8. Init MemoryWriter (Ollama + Qdrant), ensure collection exists
9. Init Watcher with 3 triggers, register as event subscriber
10. Init MemoryCurator, register as event subscriber
11. Register Telegram as event subscriber
12. Init TaskStore, start Scheduler (heartbeat loop + task checker)
13. Publish "Bus started" event
14. → Ready to serve requests
```

Shutdown reverses: stop scheduler, close memory writer, close webhook/telegram clients, close DB.

## Networking (Docker)

All containers share the `n8n_default` Docker network:

| Container | Hostname | Port | Accessed By |
|-----------|----------|------|-------------|
| `bus` | `bus` | 8300 | n8n, sensor (via localhost:8300) |
| `n8n` | `n8n` | 5678 | Browser (localhost:5678), bus (webhooks) |
| `qdrant` | `qdrant` | 6333 | Bus (memory storage) |
| `ollama` | `ollama` | 11434 | Bus (embeddings) |
| `postgres` | `postgres` | 5432 | n8n only |

The sensor server runs natively on the host and reaches the bus at `localhost:8300`. The bus reaches n8n webhooks at `http://n8n:5678/webhook/...` from inside Docker.

## Error Handling

- **Global exception handler** catches unhandled errors, logs full traceback, returns 500 JSON.
- **LLM Gateway** has circuit breaker (3 failures → OPEN, 60s recovery), rate limiter (5/min with queue), budget caps (per-call, hourly, daily).
- **Subscriber errors** are caught and logged but don't prevent other subscribers from running or event publication from completing.
- **SQLite WAL mode** with `busy_timeout=5000ms` handles concurrent reads during writes.
- **Docker restart policy** `unless-stopped` auto-recovers the bus after crashes.
