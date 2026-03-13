# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.



## Project Overview

Majordomo Event Bus — a unified event bus service that acts as the nervous system for an agent platform. Single Python process, single SQLite database, REST API. Runs locally on a Windows machine with an NVIDIA 4090.

Full requirements: `REQUIREMENTS.md`

## Architecture

Three core subsystems in one process:

1. **Event Store** — SQLite-backed event log with a multi-LOD (Level of Detail 0-3) system. Events have source, type, timestamp, parent_id for causal chains, and LOD-layered data. REST API for publish (POST `/bus/event`) and query (GET `/bus/log`, `/bus/event/{id}`, `/bus/chain/{id}`, `/bus/summary`, `/bus/current`, `/bus/chat`).

2. **Watcher** — Rule-based threshold checker. Evaluates incoming sensor events against configurable thresholds (motion, person state, system metrics). Publishes assessment events back to the bus. Fires webhooks to n8n when agent wake is needed.

3. **Memory Curator** — Evaluates conversations and notable events for long-term memory storage. Uses Haiku via the LLM Gateway. Publishes memory_decision events to the bus.

Supporting subsystems:

- **LLM Gateway** — Single abstraction for all Haiku API calls. Handles cost logging, token budgets, circuit breaker (CLOSED/OPEN/HALF-OPEN), rate limiting, dry run mode. The only place the Anthropic API key is used in the bus.
- **Scheduler** — Heartbeat pulses, one-shot and recurring scheduled tasks, quiet hours. Persists to SQLite.

## Key Design Decisions

- **No sessions.** One continuous event timeline. No session_id. Rolling chat history keyed by timestamp and conversation threading (parent_id chains).
- **LOD system.** Every event stores data at multiple levels of detail (0=summary string, 1=structured context, 2=full detail, 3=raw). Consumers request the LOD they need. Retention policies differ by LOD level.
- **Bus is the single source of truth.** Sensor server pushes to bus. n8n queries the bus for chat history, sensor state, and gap summaries. n8n no longer owns chat history or sensor polling.
- **Haiku in the bus, Sonnet in n8n.** The bus only calls Haiku (via LLM Gateway). Sonnet orchestration stays in n8n.
- **Local only.** SQLite, not Postgres. No cloud dependencies except Anthropic API for Haiku.
- **Survivable restarts.** All state in SQLite. Bus recovers and continues the same event stream after reboot.

## Event Model

Every event has: `id`, `timestamp`, `source`, `type`, `parent_id` (nullable, for causal chains), `priority` (routine/notable/urgent), and LOD 0-3 data fields.

Sources: `sensor`, `human`, `prime_agent`, `watcher`, `memory_curator`, `heartbeat`, `scheduler`, `llm_gateway`

Types: `sensor_reading`, `message`, `response`, `assessment`, `memory_decision`, `pulse`, `scheduled_wake`, `llm_call`, `observation`, `question`, `task`, `reflection`, `recall_query`

## Phased Implementation

- **Phase 1 (MVP):** Event store, sensor ingest, chat history, MVP watcher triggers (motion/person/system), LLM Gateway, memory curator, scheduler with heartbeat, query endpoints, n8n webhooks, Telegram ops channel.
- **Phase 2:** Agent tools (bus queries, scheduling, event publishing), cost visibility, recall logging, recurring tasks, Phase 2 watcher triggers, retention/pruning.
- **Phase 3:** Sub-agents, quiet hours, task expiry, dashboard, export, external integrations.

## Technical Constraints

- Python, single process, async where needed
- SQLite for all persistence (events, config, scheduler, cost tracking)
- Low overhead target: < 5% CPU
- Sensor data arrives at 200ms-1s intervals
- LLM Gateway: max 5 calls/min default, circuit breaker after 3 consecutive failures
