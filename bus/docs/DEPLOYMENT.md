# Deployment & Operations

## Prerequisites

- Docker Desktop (Windows) with WSL2 backend
- The `n8n_default` Docker network must exist (created by the n8n stack)
- An Anthropic API key for Haiku calls

## Docker Deployment (Recommended)

### First-Time Setup

```bash
# 1. Start Docker Desktop
"/c/Program Files/Docker/Docker/Docker Desktop.exe" &
# Wait for daemon to be ready:
cmd.exe //c "docker info" 2>&1 | grep "Server Version"

# 2. Start the n8n stack (creates n8n_default network)
cd /e/AI/n8n
cmd.exe //c "docker compose up -d"

# 3. Create .env file for the bus
cd /e/AI/majordomo/bus
cp .env.example .env
# Edit .env and add your ANTHROPIC_API_KEY

# 4. Build and start the bus
cmd.exe //c "docker compose up -d --build"
```

### Routine Operations

```bash
# Start (if already built)
cd /e/AI/majordomo/bus && cmd.exe //c "docker compose up -d"

# Rebuild and start (after code changes)
cd /e/AI/majordomo/bus && cmd.exe //c "docker compose up -d --build"

# Stop
cd /e/AI/majordomo/bus && cmd.exe //c "docker compose down"

# View logs (follow mode)
cmd.exe //c "docker logs -f bus"

# View recent logs
cmd.exe //c "docker logs --tail 50 bus"

# Health check
curl http://localhost:8300/health
```

### Container Details

| Setting | Value |
|---------|-------|
| Container name | `bus` |
| Image | `bus-bus:latest` |
| Base image | `python:3.10-slim` |
| Port | `8300` (host) → `8300` (container) |
| Restart policy | `unless-stopped` |
| Network | `n8n_default` (external) |
| Data volume | `bus-data` → `/app/data/` |
| DB path | `/app/data/majordomo_bus.db` |
| Static files | `/app/static/` → served at `/dashboard/` |

### Docker Compose Configuration

```yaml
services:
  bus:
    build: .
    container_name: bus
    restart: unless-stopped
    ports:
      - "8300:8300"
    environment:
      - ANTHROPIC_API_KEY=${ANTHROPIC_API_KEY}
      - DB_PATH=/app/data/majordomo_bus.db
      - OLLAMA_URL=http://ollama:11434
      - QDRANT_URL=http://qdrant:6333
      - QDRANT_COLLECTION=agent_memories
      - EMBEDDING_MODEL=nomic-embed-text
    volumes:
      - bus-data:/app/data
    networks:
      - n8n_default

networks:
  n8n_default:
    external: true

volumes:
  bus-data:
```

## Native Deployment (Fallback)

Use when Docker is unavailable or for development.

```bash
# Start
(cd /e/AI/majordomo/bus && python src/majordomo_bus/main.py) > /tmp/bus.log 2>&1 & disown

# Stop — find PID first
netstat.exe -aon | grep :8300.*LISTEN
cmd.exe //c "taskkill /PID <pid> /F"
```

**Critical notes for native:**
- Must use subshell `(cd ... && python ...)` — bare `cd && python &` in Git Bash may not preserve CWD
- DB path is relative: `majordomo_bus.db` in the working directory. Always start from `bus/`
- Never force-kill without restarting — SQLite WAL may not checkpoint, risking data loss

## Environment Variables

### Required

| Variable | Description |
|----------|-------------|
| `ANTHROPIC_API_KEY` | Anthropic API key for Haiku calls |

### Database

| Variable | Default | Description |
|----------|---------|-------------|
| `DB_PATH` | `majordomo_bus.db` | SQLite database file path |

### Server

| Variable | Default | Description |
|----------|---------|-------------|
| `HOST` | `0.0.0.0` | Bind address |
| `PORT` | `8300` | HTTP port |

### LLM Gateway

| Variable | Default | Description |
|----------|---------|-------------|
| `LLM_MODEL` | `claude-haiku-4-5-20251001` | Anthropic model ID |
| `LLM_MAX_TOKENS_PER_CALL` | `500` | Max completion tokens per call |
| `LLM_MAX_TOKENS_PER_HOUR` | `50000` | Hourly token budget |
| `LLM_MAX_TOKENS_PER_DAY` | `500000` | Daily token budget |
| `LLM_MAX_COST_PER_DAY` | `5.00` | Daily cost cap (USD) |
| `LLM_RATE_LIMIT_PER_MINUTE` | `5` | Max Haiku calls per minute |
| `LLM_QUEUE_MAX_DEPTH` | `20` | Rate limiter queue depth |
| `LLM_TIMEOUT_SECONDS` | `30` | API call timeout |
| `LLM_DRY_RUN` | `false` | Skip real API calls (for testing) |

### Circuit Breaker

| Variable | Default | Description |
|----------|---------|-------------|
| `CB_FAILURE_THRESHOLD` | `3` | Consecutive failures to trip |
| `CB_FAILURE_WINDOW_SECONDS` | `300` | Window for failure counting |
| `CB_RECOVERY_TIMEOUT_SECONDS` | `60` | Time before testing recovery |
| `CB_LATENCY_THRESHOLD_SECONDS` | `10` | Slow call threshold |

### Watcher

| Variable | Default | Description |
|----------|---------|-------------|
| `WATCHER_ENABLED` | `true` | Enable watcher triggers |

### Scheduler

| Variable | Default | Description |
|----------|---------|-------------|
| `HEARTBEAT_INTERVAL_MINUTES` | `15` | Heartbeat pulse interval |
| `HEARTBEAT_ENABLED` | `true` | Enable heartbeat loop |

### Memory / Vector Store

| Variable | Default | Description |
|----------|---------|-------------|
| `OLLAMA_URL` | `http://localhost:11434` | Ollama API for embeddings |
| `QDRANT_URL` | `http://localhost:6333` | Qdrant vector database |
| `QDRANT_COLLECTION` | `agent_memories` | Collection name |
| `EMBEDDING_MODEL` | `nomic-embed-text` | Ollama embedding model |
| `MEMORY_VECTOR_SIZE` | `768` | Vector dimensions |

### Webhooks

| Variable | Default | Description |
|----------|---------|-------------|
| `WEBHOOK_AGENT_WAKE_URL` | _(empty)_ | n8n webhook for agent wake |
| `WEBHOOK_HAIKU_ASSESSMENT_URL` | _(empty)_ | n8n webhook for LLM assessment |

### Telegram

| Variable | Default | Description |
|----------|---------|-------------|
| `TELEGRAM_BOT_TOKEN` | _(empty)_ | Telegram bot token |
| `TELEGRAM_OPS_CHANNEL_ID` | _(empty)_ | Ops channel chat ID |
| `TELEGRAM_MAIN_CHAT_ID` | _(empty)_ | Main chat for urgent alerts |

## Networking

### Docker Network Topology

```
n8n_default network
├── bus (8300)
│   ├── reaches ollama at ollama:11434
│   ├── reaches qdrant at qdrant:6333
│   └── reaches n8n at n8n:5678
├── n8n (5678)
│   └── reaches bus at bus:8300
├── qdrant (6333)
├── ollama (11434)
└── postgres (5432)
```

### Host Access

| From | To | URL |
|------|----|-----|
| Browser → Bus | Dashboard | `http://localhost:8300/dashboard/` |
| Browser → Bus | API | `http://localhost:8300/health` |
| Sensor → Bus | Event publish | `http://localhost:8300/bus/event` |
| Browser → n8n | UI | `http://localhost:5678` |
| n8n → Bus | Inside Docker | `http://bus:8300/...` |
| Bus → n8n | Webhooks | `http://n8n:5678/webhook/...` |

### n8n Tool Nodes

When configuring HTTP Request Tool nodes in n8n, use `http://host.docker.internal:8300` as the base URL (matches the existing workflow pattern for accessing host services from Docker containers).

## Health Monitoring

### Health Endpoint

```bash
curl http://localhost:8300/health
```

Response:
```json
{
  "status": "ok",
  "uptime_seconds": 3600.0,
  "event_count": 3508,
  "last_event_timestamp": "2026-03-02T03:45:14Z",
  "watcher_enabled": true,
  "circuit_breaker_state": "CLOSED",
  "db_size_bytes": 4132864
}
```

### What to Monitor

| Check | Normal | Problem |
|-------|--------|---------|
| `status` | `"ok"` | Service issue |
| `circuit_breaker_state` | `"CLOSED"` | `"OPEN"` = Haiku API failing |
| `event_count` increasing | Growing steadily | Stopped = sensor pipeline broken |
| `last_event_timestamp` | Recent (< 5 min) | Stale = no events flowing |
| `db_size_bytes` | < 100 MB | Growing fast = needs pruning |

### LLM Cost Monitoring

```bash
# Today's costs
curl http://localhost:8300/llm/costs?period=day

# This hour
curl http://localhost:8300/llm/costs?period=hour
```

### Circuit Breaker Status

```bash
curl http://localhost:8300/llm/circuit-breaker
```

If OPEN: check Anthropic API status, verify API key, check network connectivity.

## Database Management

### SQLite Location

- **Docker:** `/app/data/majordomo_bus.db` (persisted in `bus-data` volume)
- **Native:** Relative to working directory (typically `bus/majordomo_bus.db`)

### Backup

```bash
# Docker — copy DB from volume
cmd.exe //c "docker cp bus:/app/data/majordomo_bus.db ./backup_$(date +%Y%m%d).db"

# Native
cp majordomo_bus.db backup_$(date +%Y%m%d).db
```

### WAL Mode

The database uses WAL (Write-Ahead Log) mode for concurrent reads during writes. WAL creates two companion files:
- `majordomo_bus.db-wal` — write-ahead log
- `majordomo_bus.db-shm` — shared memory

**Never delete these files while the bus is running.** They checkpoint automatically.

## Troubleshooting

### Bus Won't Start

1. **Port in use:** `netstat.exe -aon | grep :8300` — kill the conflicting process
2. **Docker network missing:** `cmd.exe //c "docker network ls"` — start n8n stack first to create `n8n_default`
3. **Missing API key:** Check `.env` file has `ANTHROPIC_API_KEY`

### No Events Flowing

1. Check sensor server is running and POSTing to `http://localhost:8300/bus/event`
2. Check bus logs: `cmd.exe //c "docker logs --tail 20 bus"`
3. Check event count: `curl http://localhost:8300/health`

### Circuit Breaker Stuck OPEN

1. Check API key validity
2. Check Anthropic API status
3. Wait 60 seconds for automatic HALF_OPEN test
4. Or restart the bus to reset the breaker

### Memory Not Storing

1. Check Qdrant is running: `curl http://localhost:6333/collections`
2. Check Ollama is running: `curl http://localhost:11434/api/tags`
3. Check memory status: `curl http://localhost:8300/memory/status`
4. Check memory config: `curl http://localhost:8300/config/memory`
5. Check LLM gateway isn't in dry run: `curl http://localhost:8300/llm/config`

### Git Bash Gotchas (Windows)

- `taskkill.exe /PID` fails due to path expansion — use `cmd.exe //c "taskkill /PID <pid> /F"`
- Background processes: use `command & disown`, not shell `run_in_background`
- Paths: use `/e/AI/...` (Git Bash), not `E:\AI\...`

## Testing

```bash
cd /e/AI/majordomo/bus
python -m pytest tests/ -v
# 80 tests, ~9s runtime
```

Tests use in-memory SQLite and mock external services (Anthropic, Qdrant, Ollama). No real API calls needed.
