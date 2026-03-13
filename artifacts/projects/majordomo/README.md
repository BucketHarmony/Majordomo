# Majordomo

## Purpose

AI agent platform with event bus architecture. Unified event store, watcher system, memory curator, LLM gateway, and scheduler — all in a single Python process backed by SQLite.

## Status

Current status: **Active**

## Current Focus

Artifact system v3 — persistent, git-managed knowledge base for project context. Bus integration for agent read/write access.

## Goals

| # | Goal | Status | Priority |
|---|------|--------|----------|
| 1 | Event bus MVP (store, ingest, query) | Achieved | p0 |
| 2 | Watcher + webhook triggers | Achieved | p0 |
| 3 | LLM Gateway with budget/circuit-breaker | Achieved | p0 |
| 4 | Memory curator + Qdrant vector store | Achieved | p1 |
| 5 | Scheduler with heartbeat + tasks | Achieved | p1 |
| 6 | Artifact knowledge base | Active | p1 |

## Open Questions

| Question | Priority | Status |
|----------|----------|--------|
| How should artifact search integrate with agent context? | p1 | Open |

## Key Decisions

| # | Decision | Status |
|---|----------|--------|
| 1 | SQLite over Postgres for local-first simplicity | Accepted |
| 2 | Single process, no message queue | Accepted |
| 3 | Haiku in bus, Sonnet in n8n | Accepted |
| 4 | No sessions — one continuous timeline | Accepted |

## Assets

- Bus source: `E:\AI\majordomo\bus\`
- Docker stack: `E:\AI\n8n\docker-compose.yml`
- n8n workflow: `RroISYhLxT3GTFOW`
