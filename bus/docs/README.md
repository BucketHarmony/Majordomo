# Majordomo Event Bus

The nervous system of the Majordomo agent platform. A single Python process that receives events from all sources (sensors, humans, agents), stores them in a queryable event log with variable level of detail, runs rule-based threshold checks, and manages long-term memory formation.

## What It Does

```
Sensor Server ──POST──> Event Bus ──webhook──> n8n (Sonnet Agent)
                            │                        │
                            ├── Watcher (rules)       │
                            ├── Memory Curator (Haiku) │
                            ├── Scheduler (heartbeat)  │
                            ├── Telegram (ops)         │
                            │                          │
                            <────── POST responses ────┘
```

The bus replaces scattered state across n8n nodes with a single, persistent, queryable event stream:

- **Before:** Chat history in n8n memory nodes (lost on reimport), sensor state via direct polling, no event log, no memory audit trail.
- **After:** Everything is an event. Chat history, sensor readings, watcher assessments, agent responses, memory decisions, heartbeat pulses — all in one SQLite database, all queryable via REST.

## Quick Start

### Docker (recommended)

```bash
# Requires Docker Desktop running with n8n_default network available
cd bus/
cp .env.example .env   # Add your ANTHROPIC_API_KEY
docker compose up -d --build

# Verify
curl http://localhost:8300/health
```

### Native

```bash
cd bus/
pip install -e ".[dev]"
python -m majordomo_bus
```

### Run Tests

```bash
cd bus/
python -m pytest tests/ -v
# 80 tests, ~9s runtime
```

## Architecture at a Glance

| Component | Role | Where |
|-----------|------|-------|
| **Event Store** | SQLite-backed event log with LOD 0-3 | `store/event_store.py` |
| **Chat Store** | Rolling conversation pairs (human + agent) | `store/chat_store.py` |
| **Watcher** | Rule-based threshold checker on sensor events | `watcher/watcher.py` |
| **Memory Curator** | Evaluates conversations for long-term storage | `memory_curator/curator.py` |
| **LLM Gateway** | All Haiku API calls, cost tracking, circuit breaker | `llm_gateway/gateway.py` |
| **Scheduler** | Heartbeat pulses, one-shot/recurring tasks | `scheduling/scheduler.py` |
| **Webhook Notifier** | Fires webhooks to n8n on agent wake triggers | `notifications/webhook.py` |
| **Telegram Notifier** | Sends filtered event stream to ops channel | `notifications/telegram.py` |
| **Config Store** | Runtime-mutable settings (SQLite-backed) | `db/config_store.py` |

## Key Design Decisions

- **No sessions.** One continuous event timeline. No session_id. Rolling chat history keyed by timestamp and parent_id chains.
- **LOD system.** Every event stores data at 4 levels of detail (0=summary string, 1=structured, 2=full detail, 3=raw). Consumers request what they need.
- **Bus is the single source of truth.** Sensor server pushes to bus. n8n queries the bus. No direct polling of sensors.
- **Haiku in the bus, Sonnet in n8n.** The bus only calls Haiku (via LLM Gateway) for memory curation. Sonnet orchestration stays in n8n.
- **Survivable restarts.** All state in SQLite with WAL mode. Bus recovers and continues the same event stream after reboot.

## API Overview

The bus exposes ~30 REST endpoints across 7 route groups:

| Group | Prefix | Endpoints | Purpose |
|-------|--------|-----------|---------|
| Health | `/health` | 1 | Service health, uptime, DB stats |
| Event Bus | `/bus` | 8 | Publish, query, search, chain, summary, current, chat, context |
| Watcher | `/watcher` | 2 | Get/update trigger config |
| Scheduler | `/scheduler` | 6 | Tasks CRUD, heartbeat config |
| LLM Gateway | `/llm` | 5 | Costs, budget, config, circuit breaker |
| Config | `/config` | 8 | Memory, webhooks, telegram, subscribers |
| Memory | `/memory` | 2 | Semantic search, status |

Full API reference: [BUS_API.md](BUS_API.md)

## Event Model

Every event has:

| Field | Type | Description |
|-------|------|-------------|
| `id` | UUID | Unique event identifier |
| `timestamp` | ISO-8601 | When the event occurred |
| `source` | enum | Who produced it: `sensor`, `human`, `prime_agent`, `watcher`, `memory_curator`, `heartbeat`, `scheduler`, `llm_gateway` |
| `type` | enum | What kind: `sensor_reading`, `message`, `response`, `assessment`, `memory_decision`, `pulse`, `scheduled_wake`, `llm_call`, `observation`, `question`, `task`, `reflection`, `recall_query` |
| `parent_id` | UUID? | Links to causal parent (conversation threading) |
| `priority` | enum | `routine`, `notable`, `urgent` |
| `lod_0` | string | One-line summary |
| `lod_1` | JSON? | Structured context |
| `lod_2` | JSON? | Full detail |
| `lod_3` | JSON? | Raw data |

## Project Structure

```
bus/
├── docker-compose.yml          # Docker service definition
├── Dockerfile                  # Python 3.10-slim container
├── pyproject.toml              # Package config, dependencies
├── docs/
│   ├── README.md               # This file
│   ├── BUS_API.md              # Complete API reference
│   ├── ARCHITECTURE.md         # System design deep dive
│   ├── SUBSYSTEMS.md           # Component documentation
│   ├── DEPLOYMENT.md           # Operations guide
│   └── N8N_INTEGRATION.md      # n8n workflow integration
├── src/majordomo_bus/
│   ├── main.py                 # FastAPI app factory, lifespan
│   ├── __main__.py             # python -m entry point
│   ├── config.py               # Settings (env vars / .env)
│   ├── deps.py                 # FastAPI dependency injection
│   ├── db/
│   │   ├── schema.sql          # SQLite schema (4 tables)
│   │   ├── database.py         # Connection, WAL, migrations
│   │   └── config_store.py     # Key-value config in SQLite
│   ├── models/
│   │   ├── event.py            # Event, EventCreate, EventResponse, ChatPair
│   │   ├── scheduler.py        # TaskCreate, TaskResponse, TaskStatus
│   │   ├── llm.py              # LLMCallResult, BudgetConfig, LLMConfig
│   │   ├── health.py           # HealthResponse
│   │   └── config.py           # MemoryConfig, WebhookConfig, TelegramOpsConfig
│   ├── store/
│   │   ├── event_store.py      # Core event CRUD + search + subscribe
│   │   └── chat_store.py       # Conversation pair assembly
│   ├── routes/
│   │   ├── bus.py              # /bus/* endpoints
│   │   ├── health.py           # /health
│   │   ├── watcher_routes.py   # /watcher/*
│   │   ├── scheduler_routes.py # /scheduler/*
│   │   ├── llm_routes.py       # /llm/*
│   │   ├── config_routes.py    # /config/*
│   │   └── memory_routes.py    # /memory/*
│   ├── watcher/
│   │   ├── watcher.py          # Main watcher (subscribes to events)
│   │   └── triggers/
│   │       ├── base.py         # BaseTrigger ABC
│   │       ├── motion.py       # W-01: Motion threshold
│   │       ├── person_state.py # W-02: Person state change
│   │       └── system_anomaly.py # W-07: System metrics
│   ├── memory_curator/
│   │   ├── curator.py          # Memory evaluation pipeline
│   │   ├── memory_writer.py    # Ollama embeddings + Qdrant storage
│   │   └── prompts.py          # Curator prompt templates
│   ├── llm_gateway/
│   │   ├── gateway.py          # LLMGateway (Anthropic client)
│   │   ├── circuit_breaker.py  # CLOSED/OPEN/HALF_OPEN state machine
│   │   ├── rate_limiter.py     # Token-bucket rate limiter
│   │   ├── budget.py           # Per-call/hour/day token limits
│   │   └── cost_logger.py      # Cost tracking in SQLite
│   ├── scheduling/
│   │   ├── scheduler.py        # Heartbeat loop + task checker
│   │   └── task_store.py       # Task CRUD in SQLite
│   ├── notifications/
│   │   ├── webhook.py          # n8n webhook notifier
│   │   └── telegram.py         # Telegram ops channel
│   └── middleware/
│       └── error_handler.py    # Global exception handler
├── static/                     # Dashboard UI (served at /dashboard/)
└── tests/                      # 80 tests (pytest-asyncio)
```

## Environment Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `DB_PATH` | `majordomo_bus.db` | SQLite database path |
| `ANTHROPIC_API_KEY` | _(required)_ | For Haiku calls via LLM Gateway |
| `OLLAMA_URL` | `http://localhost:11434` | Ollama for embeddings |
| `QDRANT_URL` | `http://localhost:6333` | Qdrant for vector memory |
| `QDRANT_COLLECTION` | `agent_memories` | Qdrant collection name |
| `EMBEDDING_MODEL` | `nomic-embed-text` | Ollama embedding model |
| `WEBHOOK_AGENT_WAKE_URL` | _(empty)_ | n8n webhook for agent wake |
| `WEBHOOK_HAIKU_ASSESSMENT_URL` | _(empty)_ | n8n webhook for assessment |
| `TELEGRAM_BOT_TOKEN` | _(empty)_ | Telegram bot token |
| `TELEGRAM_OPS_CHANNEL_ID` | _(empty)_ | Ops channel for events |
| `TELEGRAM_MAIN_CHAT_ID` | _(empty)_ | Main chat for urgent alerts |
| `LLM_MODEL` | `claude-haiku-4-5-20251001` | Haiku model ID |
| `LLM_DRY_RUN` | `false` | Skip real API calls |
| `LLM_RATE_LIMIT_PER_MINUTE` | `5` | Max Haiku calls/min |
| `LLM_MAX_COST_PER_DAY` | `5.00` | Daily cost cap ($) |
| `HEARTBEAT_INTERVAL_MINUTES` | `15` | Pulse interval |
| `WATCHER_ENABLED` | `true` | Enable watcher triggers |

See [DEPLOYMENT.md](DEPLOYMENT.md) for full configuration reference.

## Documentation

| Document | Contents |
|----------|----------|
| [BUS_API.md](BUS_API.md) | Complete REST API reference with examples |
| [ARCHITECTURE.md](ARCHITECTURE.md) | System design, data flow, event model |
| [SUBSYSTEMS.md](SUBSYSTEMS.md) | Watcher, Memory Curator, LLM Gateway, Scheduler details |
| [DEPLOYMENT.md](DEPLOYMENT.md) | Docker setup, networking, operations |
| [N8N_INTEGRATION.md](N8N_INTEGRATION.md) | n8n workflow, agent tools, webhooks |

## Tech Stack

- **Python 3.10** / FastAPI / uvicorn
- **SQLite** (WAL mode) via aiosqlite
- **Anthropic SDK** (Haiku 4.5) for memory curation
- **Ollama** (nomic-embed-text) for embeddings
- **Qdrant** for vector memory storage
- **httpx** for async HTTP (webhooks, Ollama, Qdrant)
- **Docker** for deployment

## License

Private project.
