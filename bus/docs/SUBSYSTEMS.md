# Subsystems

Detailed documentation of each bus subsystem: what it does, how it works, how to configure it.

## Watcher

**Purpose:** Evaluates incoming sensor events against configurable thresholds. When a threshold is crossed, publishes an assessment event and optionally fires a webhook to wake the agent.

**Source:** `watcher/watcher.py`, `watcher/triggers/`

### How It Works

1. Watcher registers as an event subscriber via `event_store.subscribe()`
2. On every event, checks: is it from `source=sensor`? If not, skip.
3. Passes the event to each registered trigger
4. If a trigger returns a result dict, watcher publishes an assessment event with `parent_id` pointing to the sensor event
5. If the result contains `trigger_wake: true` and a webhook URL is configured, fires the webhook to n8n

```
sensor_reading ──> Watcher._on_event()
                      │
                      ├── MotionTrigger.evaluate()
                      ├── PersonStateTrigger.evaluate()
                      └── SystemAnomalyTrigger.evaluate()
                            │
                            └── if triggered: publish assessment + fire webhook
```

### Triggers

#### W-01: Motion Threshold (`motion.py`)

Fires when motion exceeds a configurable threshold.

| Parameter | Default | Description |
|-----------|---------|-------------|
| `threshold` | 15.0 | Motion value that triggers alert |
| `cooldown_seconds` | 60.0 | Minimum time between fires |

**Input:** `event.lod_1.motion` (float)
**Output:** `{"trigger": "motion_threshold", "motion": 18.2, "threshold": 15.0, "baseline": 2.1, "multiplier": 8.7, "summary": "Motion spike 18.2, 8.7x baseline", "trigger_wake": true}`

#### W-02: Person State Change (`person_state.py`)

Fires when room occupancy changes (person enters or leaves).

| Parameter | Default | Description |
|-----------|---------|-------------|
| `debounce_seconds` | 5.0 | New count must persist this long before firing |

**Input:** `event.lod_1.person_count` (int)
**Output:** `{"trigger": "person_state_change", "action": "entered"|"left", "old_count": 0, "new_count": 1, "duration_seconds": 3240.0, "face_identity": "bucket", "trigger_wake": true}`

The debounce prevents flickering detections from generating multiple events.

#### W-07: System Anomaly (`system_anomaly.py`)

Fires when system metrics cross concerning thresholds.

| Parameter | Default | Description |
|-----------|---------|-------------|
| `gpu_temp_threshold` | 80.0 | GPU temperature (Celsius) |
| `gpu_util_threshold` | 95.0 | GPU utilization (%) |
| `gpu_util_sustained_seconds` | 300.0 | GPU util must exceed threshold for this long |
| `cpu_threshold` | 90.0 | CPU usage (%) |
| `memory_threshold` | 90.0 | RAM usage (%) |
| `cooldown_seconds` | 300.0 | Per-metric cooldown |

**Input:** `event.lod_1.{gpu_temp, gpu_util, cpu_percent, memory_percent}`
**Output:** `{"trigger": "system_anomaly", "alerts": [...], "summary": "System anomaly: gpu_temp=82.0", "trigger_wake": true}`

GPU utilization requires sustained high readings (default 5 minutes) to avoid false positives during short GPU bursts.

### Configuration

Runtime config via REST:

```
GET /watcher/config
PUT /watcher/config
```

Example:
```json
{
  "enabled": true,
  "triggers": {
    "motion_threshold": {
      "enabled": true,
      "threshold": 20.0,
      "cooldown_seconds": 120.0
    },
    "person_state_change": {
      "enabled": true,
      "debounce_seconds": 10.0
    },
    "system_anomaly": {
      "enabled": true,
      "gpu_temp_threshold": 85.0
    }
  }
}
```

---

## Memory Curator

**Purpose:** Evaluates agent conversations for long-term memory storage. Uses Haiku (via LLM Gateway) to score importance, then writes significant memories to Qdrant vector store via Ollama embeddings.

**Source:** `memory_curator/curator.py`, `memory_curator/memory_writer.py`, `memory_curator/prompts.py`

### How It Works

1. Curator registers as event subscriber
2. Listens for `source=prime_agent, type=response` events
3. When triggered:
   a. Finds the parent human message via `parent_id`
   b. Gets current sensor context and recent event summary
   c. Calls Haiku via LLM Gateway with the curator prompt
   d. Parses the JSON response for importance score and memory text
   e. Applies adaptive threshold (base + daily decay)
   f. If `should_store`: embeds via Ollama, upserts to Qdrant
   g. Publishes a `memory_decision` event regardless of outcome

```
prime_agent response event
    │
    ├── Fetch parent human message (lod 1)
    ├── Fetch current sensor state
    ├── Fetch 30-min event summary
    │
    ├── Call Haiku: "Rate this exchange 1-10"
    │   Returns: {importance, should_store, reasoning, memory_text, tags}
    │
    ├── Apply adaptive threshold
    │   effective_threshold = base_threshold + (memories_today * decay_factor)
    │   If importance >= urgent_override (9.0) → always store
    │   If importance < effective_threshold → skip
    │
    ├── If storing:
    │   ├── Ollama embed(memory_text) → vector
    │   └── Qdrant upsert(vector, payload)
    │
    └── Publish memory_decision event
```

### Adaptive Threshold

The threshold rises throughout the day to prevent low-value memory accumulation:

| Memories Today | Effective Threshold | Effect |
|---------------|-------------------|--------|
| 0 | 3.0 | Low bar — most notable things stored |
| 5 | 5.5 | Moderate — only moderately important |
| 10 | 8.0 | High bar — only very significant |
| 18+ | 12.0+ | Effectively blocked (except urgent override) |

Urgent override (importance >= 9.0) always stores regardless of threshold.
Counter resets daily at midnight UTC.

### Curator Prompt

The prompt asks Haiku to return JSON with:
- `importance` (1-10): significance rating
- `should_store` (bool): recommended action
- `reasoning` (string): one-sentence explanation
- `memory_text` (string): max 80 words, the memory to store
- `tags` (object): `who_present`, `time_of_day`, `setting`, `mood`

### Memory Writer (Qdrant Integration)

`MemoryWriter` handles:
1. **Collection management:** Creates the Qdrant collection on startup if it doesn't exist (cosine similarity, 768-dim vectors)
2. **Embedding:** Sends text to Ollama's `/api/embeddings` endpoint using `nomic-embed-text`
3. **Storage:** Upserts points to Qdrant with payload containing `content` and `metadata`
4. **Search:** Embeds the query, then searches Qdrant with optional score threshold

### Configuration

```
GET /config/memory
PUT /config/memory
```

```json
{
  "base_importance_threshold": 3.0,
  "decay_factor": 0.5,
  "max_per_exchange": 2,
  "urgent_override_threshold": 9.0,
  "enabled": true
}
```

---

## LLM Gateway

**Purpose:** Single abstraction for all Haiku API calls. Handles cost logging, token budgets, circuit breaker, rate limiting, and dry run mode. The only place the Anthropic API key is used in the bus.

**Source:** `llm_gateway/gateway.py`, `llm_gateway/circuit_breaker.py`, `llm_gateway/rate_limiter.py`, `llm_gateway/budget.py`, `llm_gateway/cost_logger.py`

### Call Flow

Every `gateway.complete()` call passes through 5 gates:

```
1. Circuit Breaker ──> Is the circuit OPEN? → Reject immediately
2. Budget Check ────> Would this exceed per-call/hourly/daily limits? → Reject
3. Rate Limiter ───> Token available? → Proceed. Queue full? → Reject. Else wait.
4. Dry Run Check ──> If dry_run=true → Return stub, skip API call
5. Anthropic API ──> Call Haiku → Record success/failure → Log cost → Publish event
```

### Circuit Breaker

Three-state machine: CLOSED → OPEN → HALF_OPEN → CLOSED

```
CLOSED (normal operation)
    │
    ├── 3 consecutive failures ────> OPEN
    ├── 5 failures in 5 minutes ──> OPEN
    └── 3 consecutive slow calls ─> OPEN (latency > 10s)

OPEN (all calls rejected)
    │
    └── After 60 seconds ─────────> HALF_OPEN

HALF_OPEN (testing recovery)
    │
    ├── Test call succeeds ───────> CLOSED
    └── Test call fails ──────────> OPEN
```

### Rate Limiter

Token-bucket algorithm with async queue:

| Parameter | Default | Description |
|-----------|---------|-------------|
| `max_per_minute` | 5 | Token refill rate |
| `queue_max_depth` | 20 | Max queued calls before rejection |

Tokens refill continuously at `max_per_minute / 60` per second. If no token is available, the call waits in a queue (polling every 500ms). If the queue exceeds max depth, the call is rejected.

### Budget Tracker

Checks three limits against the `llm_cost_log` table:

| Limit | Default | Scope |
|-------|---------|-------|
| `max_tokens_per_call` | 500 | Single call max_tokens parameter |
| `max_tokens_per_hour` | 50,000 | Rolling 1-hour total (prompt + completion) |
| `max_tokens_per_day` | 500,000 | Rolling 24-hour total |
| `max_cost_per_day` | $5.00 | Rolling 24-hour cost |

### Cost Logger

Every Haiku call (success or failure) is logged to the `llm_cost_log` SQLite table. Pricing:
- Haiku input: $0.80 / 1M tokens
- Haiku output: $4.00 / 1M tokens

Cost summaries available via REST:
```
GET /llm/costs?period=hour|day|week
```

### Configuration

```
GET /llm/config         # model, dry_run, rate_limit, timeout
PUT /llm/config
GET /llm/budget         # token/cost limits
PUT /llm/budget
GET /llm/circuit-breaker # state, failure_count
```

---

## Scheduler

**Purpose:** Manages periodic heartbeat pulses and one-shot/recurring scheduled tasks. Fires webhooks to n8n when tasks are due.

**Source:** `scheduling/scheduler.py`, `scheduling/task_store.py`

### Two Background Loops

The scheduler runs two async tasks:

1. **Heartbeat loop** — fires every `heartbeat_interval_minutes` (default 15)
   - Publishes a pulse event with current room status
   - Includes: sensor summary, time since last human message, pending task count

2. **Task checker loop** — runs every 10 seconds
   - Expires overdue tasks (past `expires_at`)
   - Fires due tasks (past `wake_at`)
   - For each fired task: marks as `fired`, publishes `scheduled_wake` event, fires webhook

### Task Lifecycle

```
POST /scheduler/task
    │
    └── status: PENDING
         │
         ├── wake_at reached ──> status: FIRED
         │                        ├── publish scheduled_wake event
         │                        └── fire n8n webhook
         │
         ├── expires_at reached ──> status: EXPIRED
         │
         └── DELETE /scheduler/task/{id} ──> status: CANCELLED
```

### Task Creation

```json
POST /scheduler/task
{
  "reason": "Morning check-in",
  "wake_at": "2026-03-02T08:00:00Z",
  "context": {"note": "Bucket asked for a sunrise report"},
  "priority": "routine",
  "created_by": "prime_agent",
  "expires_in_minutes": 120
}
```

Or interval-based:
```json
{
  "reason": "Follow up on motion spike",
  "wake_in_minutes": 30,
  "priority": "notable",
  "created_by": "prime_agent"
}
```

### Heartbeat Pulse Content

```
LOD 0: "Pulse #47, Bucket present, quiet, last message 22min ago, 3 pending tasks"
LOD 1: {"pulse_number": 47, "sensor_summary": "Bucket present, quiet",
         "pending_tasks": 3}
```

---

## Chat Store

**Purpose:** Assembles rolling conversation pairs from the event log. Pairs human messages with their agent responses, including inline recall queries.

**Source:** `store/chat_store.py`

### How It Works

`GET /bus/chat?last=10` returns the last 10 conversation pairs:

```json
[
  {
    "human_event": { "id": "...", "data": {"text": "Hello", "channel": "dashboard"} },
    "response_event": { "id": "...", "data": {"text": "Hi! How are you?"} },
    "inline_events": [
      { "id": "...", "type": "recall_query", "data": {...} }
    ]
  }
]
```

For each pair:
1. Query `events WHERE source='human' AND type='message'` (last N, reverse chronological)
2. For each human message, find `events WHERE parent_id=? AND source='prime_agent' AND type='response'`
3. Find inline events: `events WHERE parent_id=? AND type='recall_query'`

This replaces n8n's `memoryBufferWindow`. Chat history survives container restarts, workflow reimports, and reboots.

---

## Notifications

### Webhook Notifier

**Purpose:** Fires HTTP POST webhooks to n8n when the watcher or scheduler determines the agent should wake.

**Source:** `notifications/webhook.py`

Two configurable webhook URLs:
- `agent_wake_url` — called by watcher (assessment with `trigger_wake`) and scheduler (task fires)
- `haiku_assessment_url` — called when a watcher event needs LLM-level assessment (future)

Payload:
```json
{
  "event_id": "abc-123",
  "summary": "Motion spike 18.2, 8.7x baseline",
  "priority": "notable"
}
```

### Telegram Notifier

**Purpose:** Sends filtered event stream to Telegram ops channel. Registered as an event subscriber.

**Source:** `notifications/telegram.py`

Per-trigger routing configuration:

| Action | Behavior |
|--------|----------|
| `log_only` | Event logged to bus, not sent to Telegram |
| `notify` | Sent to ops channel |
| `urgent_notify` | Sent to ops channel AND main chat |

Default routing:

| Trigger | Action |
|---------|--------|
| `motion_threshold` | `log_only` |
| `person_state_change` | `notify` |
| `system_anomaly` | `urgent_notify` |
| `scheduled_wake` | `notify` |
| `memory_decision` | `log_only` |
| `llm_call` | `log_only` |
| `budget_exceeded` | `urgent_notify` |
| `circuit_breaker` | `urgent_notify` |

Message format: `{emoji} [{HH:MM}] {lod_0 summary}`

---

## Config Store

**Purpose:** Key-value store backed by SQLite for runtime-mutable settings. Supports JSON-serialized values.

**Source:** `db/config_store.py`

### Methods

- `get(key, default)` — read a config value
- `set(key, value)` — write/overwrite a config value
- `delete(key)` — remove a config key
- `seed_defaults(defaults)` — populate default values on first run (won't overwrite existing)

### Default Config Keys

| Key | Purpose | REST Endpoint |
|-----|---------|--------------|
| `memory` | Memory curator thresholds | `GET/PUT /config/memory` |
| `webhooks` | Webhook URLs for n8n | `GET/PUT /config/webhooks` |
| `telegram_ops` | Telegram bot config + routing | `GET/PUT /config/telegram_ops` |
| `subscribers` | Per-subscriber default LOD levels | `GET/PUT /config/subscribers` |
