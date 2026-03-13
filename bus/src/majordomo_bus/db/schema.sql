-- Majordomo Event Bus schema (idempotent)

CREATE TABLE IF NOT EXISTS events (
    id            TEXT PRIMARY KEY,
    timestamp     TEXT NOT NULL,      -- ISO-8601
    source        TEXT NOT NULL,
    type          TEXT NOT NULL,
    parent_id     TEXT,
    priority      TEXT NOT NULL DEFAULT 'routine',
    snapshot_url  TEXT,
    lod_0         TEXT NOT NULL DEFAULT '',
    lod_1         TEXT,               -- JSON
    lod_2         TEXT,               -- JSON
    lod_3         TEXT,               -- JSON
    trigger       TEXT,               -- what initiated this event chain: human, watcher, scheduler, heartbeat, etc.
    camera        TEXT,               -- camera source: webcam, oakd, etc.
    agent_id      TEXT                -- agent identity: domo, local-llama, etc.
);

CREATE INDEX IF NOT EXISTS idx_events_timestamp   ON events(timestamp);
CREATE INDEX IF NOT EXISTS idx_events_source      ON events(source);
CREATE INDEX IF NOT EXISTS idx_events_type        ON events(type);
CREATE INDEX IF NOT EXISTS idx_events_parent_id   ON events(parent_id);
CREATE INDEX IF NOT EXISTS idx_events_src_type    ON events(source, type);
CREATE INDEX IF NOT EXISTS idx_events_priority    ON events(priority);
-- idx_events_trigger created by migration (column may not exist in legacy DBs)
-- idx_events_camera created by migration (column may not exist in legacy DBs)
-- idx_events_agent_id created by migration (column may not exist in legacy DBs)

CREATE TABLE IF NOT EXISTS scheduler_tasks (
    task_id     TEXT PRIMARY KEY,
    wake_at     TEXT NOT NULL,      -- ISO-8601
    reason      TEXT NOT NULL,
    context     TEXT,               -- JSON
    priority    TEXT NOT NULL DEFAULT 'routine',
    recurrence  TEXT,
    cron        TEXT,
    created_by  TEXT NOT NULL DEFAULT 'api',
    expires_at  TEXT,               -- ISO-8601
    status      TEXT NOT NULL DEFAULT 'pending',
    created_at  TEXT NOT NULL       -- ISO-8601
);

CREATE INDEX IF NOT EXISTS idx_tasks_wake_at ON scheduler_tasks(wake_at);
CREATE INDEX IF NOT EXISTS idx_tasks_status  ON scheduler_tasks(status);

CREATE TABLE IF NOT EXISTS config (
    key   TEXT PRIMARY KEY,
    value TEXT               -- JSON
);

CREATE TABLE IF NOT EXISTS llm_cost_log (
    call_id           TEXT PRIMARY KEY,
    timestamp         TEXT NOT NULL,
    purpose           TEXT NOT NULL,
    model             TEXT NOT NULL,
    prompt_tokens     INTEGER NOT NULL DEFAULT 0,
    completion_tokens INTEGER NOT NULL DEFAULT 0,
    cost_dollars      REAL NOT NULL DEFAULT 0.0,
    latency_ms        REAL NOT NULL DEFAULT 0.0,
    success           INTEGER NOT NULL DEFAULT 1
);

CREATE INDEX IF NOT EXISTS idx_llm_cost_timestamp ON llm_cost_log(timestamp);
CREATE INDEX IF NOT EXISTS idx_llm_cost_purpose   ON llm_cost_log(purpose);

CREATE TABLE IF NOT EXISTS agents (
    agent_id      TEXT PRIMARY KEY,
    display_name  TEXT NOT NULL,
    agent_type    TEXT NOT NULL DEFAULT 'remote',   -- remote (n8n/API) or local (Ollama)
    model         TEXT NOT NULL DEFAULT '',
    wake_url      TEXT NOT NULL DEFAULT '',
    wake_on       TEXT NOT NULL DEFAULT '[]',       -- JSON array of event types
    memory_enabled INTEGER NOT NULL DEFAULT 1,
    enabled       INTEGER NOT NULL DEFAULT 1,
    config        TEXT NOT NULL DEFAULT '{}'         -- JSON for extra settings
);
