# Majordomo Event Bus — Requirements Document

## Overview

A unified event bus service that acts as the nervous system for the Majordomo agent platform. It receives events from all sources (sensors, humans, agents), stores them in a queryable graph with variable level of detail, runs rule-based threshold checks, and manages long-term memory formation.

One Python process. One SQLite database. Three functions: event store, watcher, memory curator.

---

## Actors

| Actor | Description |
|-------|-------------|
| **Bucket** | Human operator. Reads the bus via Telegram or direct query. Primary user. |
| **Sensor Server** | Existing CV + system metrics service. Publishes raw sensor data to the bus. |
| **Watcher** | Rule-based threshold checker inside the bus. Evaluates raw sensor events and publishes assessed events. |
| **Memory Curator** | Haiku-based evaluator inside the bus. Decides what's worth storing in long-term memory. |
| **Prime Agent** | The main Sonnet-based introspective agent. Reads from the bus, publishes responses. Orchestrated by n8n. |
| **n8n** | Workflow orchestration layer. Handles agent conversations, Telegram integration, Haiku judgment calls. Reads from and writes to the bus via REST. |
| **Sub-Agent** | Future specialized agents (project manager, research agent, etc.) that publish and subscribe via the bus. |
| **External System** | Future integrations (Claude Code, home automation, external APIs) that publish and subscribe via the bus. |

---

## User Stories

### Event Publishing

**S-01: Sensor publishes events**
As the sensor server, I publish a sensor reading to the bus after every analysis cycle so that all downstream consumers can see the current state of the room.
- Acceptance: POST to `/bus/event` with source=sensor, type=sensor_reading, LOD 0-3 data
- Frequency: every 200ms-1s depending on config
- LOD 0: "Motion 7.8, Bucket present, 141 lux"
- LOD 1: structured sensor summary (motion, brightness, person count, face identity, object list with durations)
- LOD 2: full detection data (confidences, positions, tracking IDs, scene description, system metrics, weather)
- LOD 3: raw JSON payload from sensor server

**S-02: Human publishes messages**
As n8n, I publish Bucket's message to the bus when it arrives via chat widget or Telegram so that the full conversation is part of the event stream.
- Acceptance: POST to `/bus/event` with source=human, type=message
- LOD 0: first 100 chars of message
- LOD 1: full message text + source channel (telegram/chat)
- LOD 2: full message + metadata (timestamp, channel, thread_id)

**S-03: Prime agent publishes responses**
As n8n, I publish the prime agent's response to the bus after it completes so that the response is part of the event stream and available to the memory curator.
- Acceptance: POST to `/bus/event` with source=prime_agent, type=response
- LOD 0: first 100 chars or agent-written summary
- LOD 1: full response text
- LOD 2: full response + token usage + memories accessed + processing time

**S-07: Prime agent publishes self-initiated events**
As the prime agent (via n8n tool), I can publish events that aren't direct responses to human messages so that my observations, questions, and tasks are part of the event stream.
- Event types:
  - `observation` — agent notices something during a heartbeat or event-triggered wake. Example: "Bucket has been at desk for 6 hours straight"
  - `question` — agent wants to ask Bucket something non-urgently. Example: "The GPU has been running hot all afternoon — is something rendering?"
  - `task` — agent creates a task or todo for itself or Bucket. Example: "Need to check sensor calibration after the tracking resets tonight"
  - `reflection` — agent notes something about its own state or processing. Example: "My last 3 responses have been verbose — trying to compress"
- LOD 0: short summary of the observation/question/task/reflection
- LOD 1: full text + trigger context (what prompted this)
- LOD 2: full agent context at time of event (what it was seeing, what woke it)
- Routing: observations and reflections are logged. Questions can trigger Telegram notification to Bucket (configurable in O-01 ops config). Tasks are logged and visible in gap summaries.

**S-04: Watcher publishes assessments**
As the watcher, I publish an assessed event when a raw sensor event crosses a threshold so that downstream consumers know something significant happened without parsing raw sensor data.
- Acceptance: POST to `/bus/event` with source=watcher, type=assessment
- LOD 0: "Motion spike 18.2, 8.7x baseline" or "Person left after 54min"
- LOD 1: trigger type, threshold crossed, current value, baseline value, recommended action
- LOD 2: full sensor context at time of trigger + recent event history

**S-05: Memory curator publishes decisions**
As the memory curator, I publish my storage decision to the bus so that memory formation is visible and auditable.
- Acceptance: POST to `/bus/event` with source=memory_curator, type=memory_decision
- LOD 0: "Stored: Bucket described majordomo path (importance 7)" or "No memory formed"
- LOD 1: full memory text + tags + importance score + reasoning
- LOD 2: input that was evaluated (conversation pair + context) + full curator response

**S-06: Heartbeat publishes pulse**
As a scheduled timer, I publish a heartbeat event on a regular interval so that the system has a continuous record of time passing even when nothing else happens.
- Acceptance: POST to `/bus/event` with source=heartbeat, type=pulse
- LOD 0: "Pulse #47, room quiet, Bucket absent"
- LOD 1: current sensor summary + time since last human message + time since last agent wake
- Frequency: configurable, starting at every 10-15 minutes

---

### Event Querying

**Q-01: Get recent log at LOD 0**
As any subscriber, I query the bus for a chronological summary of recent events so that I can see what happened at a glance.
- Endpoint: GET `/bus/log?since={timestamp}&lod=0`
- Returns: list of LOD 0 summary lines with timestamps and sources
- Use case: prime agent wake-up context, Bucket checking Telegram, ops monitoring

**Q-02: Drill into specific event**
As the prime agent, I query a specific event at higher LOD so that I can investigate something that looks interesting in the summary log.
- Endpoint: GET `/bus/event/{id}?lod={0-3}`
- Returns: event data at requested LOD
- Use case: agent sees "Motion spike 22.6" at LOD 0, drills to LOD 1 for context

**Q-03: Filter by source**
As Bucket, I query events from a specific source so that I can see what a particular part of the system has been doing.
- Endpoint: GET `/bus/log?source={source}&since={timestamp}&lod={level}`
- Returns: filtered event list
- Use case: "show me all watcher assessments today" or "show me all memory decisions"

**Q-04: Filter by type**
As the prime agent, I query events of a specific type so that I can see patterns in one kind of event.
- Endpoint: GET `/bus/log?type={type}&since={timestamp}&lod={level}`
- Returns: filtered event list
- Use case: "show me all person_entered events this week"

**Q-05: Get causal chain**
As Bucket (debugging), I query the causal chain for a specific event so that I can trace from trigger to resolution.
- Endpoint: GET `/bus/chain/{id}`
- Returns: ordered list of events linked by parent_id (sensor_reading → watcher_assessment → agent_wake → agent_response)
- Use case: "why did the agent wake up at 3 AM?" → trace back to the trigger

**Q-06: Get gap summary**
As n8n (preparing agent context), I query a summary of events since the agent's last activation so that the agent knows what happened while it was asleep.
- Endpoint: GET `/bus/summary?since={last_wake_timestamp}`
- Returns: event count by type, notable events at LOD 0, time elapsed, current sensor snapshot
- Use case: injected into prime agent context at every wake-up

**Q-07: Get stats**
As Bucket, I query event statistics so that I can understand system behavior over time.
- Endpoint: GET `/bus/stats?period={hour|day|week}`
- Returns: events per source, events per type, trigger frequency, memory formation rate, agent wake count
- Use case: "is the watcher firing too often?" or "how many memories formed today?"

**Q-08: Get temporal context**
As the prime agent or Bucket, I query all events within a time window around a specific event so that I can see what else was happening at the same time.
- Endpoint: GET `/bus/context/{event_id}?window=5min`
- Returns: all events within ±window of the specified event, at the requesting subscriber's default LOD
- Use case: "What was happening in the room when this motion spike occurred?" — returns sensor readings, watcher assessments, human messages, agent responses, all within the window
- Distinct from causal chains (Q-05): causal chains trace parent_id links. Temporal context shows co-occurring events regardless of causal relationship.

---

### Watcher (Rule-Based Threshold Checking)

**MVP triggers — implement in Phase 1:**

**W-01: Motion threshold trigger**
As the watcher, I fire an assessed event when motion exceeds a configurable threshold so that downstream systems are alerted to significant movement.
- Default threshold: motion > 15
- Cooldown: don't re-fire for same trigger type within 60 seconds
- Assessment: includes current motion, baseline for this hour, multiplier

**W-02: Person state change trigger**
As the watcher, I fire an assessed event when person count changes (entered or left) so that the system knows when the room occupancy changed.
- Trigger: person_count differs from previous reading for > 5 seconds (debounce flickering)
- Assessment: entered/left, how long previous state lasted, face identity if available

**W-07: System anomaly trigger**
As the watcher, I fire an assessed event when system metrics cross concerning thresholds so that hardware problems are caught early.
- Triggers: GPU temp > 80°C, GPU util > 95% sustained 5min, CPU > 90%, memory > 90%
- Assessment: which metric, current value, duration at elevated level

**Phase 2 triggers — add after MVP pattern is proven:**

**W-03: Face recognition trigger**
As the watcher, I fire an assessed event when a known face is recognized or lost so that the system knows who is present.
- Trigger: known identity appears (not seen in last 60s) or disappears (was seen, now absent for 60s)
- Debounce: 60 seconds both ways to avoid flicker
- Assessment: who, confidence, how long since last seen

**W-04: Brightness change trigger**
As the watcher, I fire an assessed event when brightness changes significantly so that the system knows about lighting transitions.
- Threshold: > 50 lux change from rolling average
- Assessment: current lux, previous average, likely cause (time of day, lights toggled)

**W-05: Unusual stillness trigger**
As the watcher, I fire an assessed event when motion has been below threshold for an extended period while a person is present so that prolonged inactivity is noticed.
- Threshold: motion < 1.0 for > 10 minutes with person_count > 0
- Assessment: duration of stillness, person identity, time of day

**W-06: Weather change trigger**
As the watcher, I fire an assessed event when weather conditions change significantly so that the system notices environmental shifts.
- Triggers: precipitation starts/stops, temperature change > 5°F in 30 minutes, AQI crosses unhealthy threshold
- Assessment: what changed, previous value, current value

**W-08: Configurable thresholds**
As Bucket, I can update watcher thresholds without restarting the service so that I can tune sensitivity based on experience.
- Endpoint: GET/PUT `/watcher/config`
- Includes: all thresholds, cooldown periods, enable/disable per trigger type
- Persisted: saved to config file, survives restart

**W-09: Quiet hours**
As Bucket, I can set quiet hours during which only urgent triggers fire notifications so that I'm not disturbed at night for routine events.
- Config: start_hour, end_hour, override for urgent priority
- Effect: during quiet hours, notable events are logged but don't trigger n8n webhook. Urgent events still fire.

---

### Memory Curator

**M-01: Evaluate conversations for memory**
As the memory curator, I evaluate each agent conversation (human message + agent response + sensor context) for long-term storage so that significant exchanges are preserved.
- Trigger: every time a prime_agent response event is published
- Input: conversation pair from bus + surrounding sensor context from bus (LOD 1) + recent event summary
- Output: store decision published as memory_decision event
- LLM: Haiku call with curator prompt
- Storage: if storing, write to vector store with context tags populated from bus data

**M-02: Evaluate notable non-conversation events for memory**
As the memory curator, I evaluate notable watcher events for standalone memory formation so that significant environmental events are remembered even if no conversation occurred.
- Trigger: watcher publishes an event with priority=notable or priority=urgent AND no agent conversation in last 10 minutes
- Input: watcher assessment at LOD 1 + recent event context
- Output: store decision
- Example: "Bucket absent for 6 hours, longest gap this week" → stored as standalone memory

**M-03: Context tags from bus data**
As the memory curator, I populate memory context tags automatically from bus data so that memories carry rich environmental context.
- who_present: from most recent face recognition events
- time_of_day: from event timestamp
- setting: from most recent sensor LOD 1 (brightness + weather summary)
- mood: assessed by Haiku from conversation tone
- No manual context assembly needed — the bus has everything

**M-04: Memory decision logging**
As Bucket, I can see all memory formation decisions in the bus log so that I can audit what's being remembered and what's being discarded.
- Every evaluation produces a memory_decision event regardless of outcome
- LOD 0: "Stored: ..." or "No memory formed"
- LOD 1: includes Haiku's reasoning
- Use case: "why didn't it remember that?" → check the memory_decision event

**M-05: Memory formation rate limiting**
As the memory curator, I use adaptive thresholds so that the vector store doesn't fill with low-value memories but genuinely significant events always get through.
- Max 2 memories per conversation exchange (existing rule)
- Base importance threshold: 3 (don't store trivial observations)
- Adaptive threshold for standalone (non-conversation) memories: `effective_threshold = base_threshold + (standalone_memories_today * decay_factor)`
- Default decay_factor: 0.5 (so after 5 standalone memories today, threshold rises from 3 to 5.5 — still passable for significant events)
- Urgent override: importance 9+ always stored regardless of adaptive threshold
- Configurable via `/config/memory`: base_threshold, decay_factor, max_per_exchange, urgent_override_threshold

---

### Scheduler

**SC-01: Heartbeat schedule**
As Bucket, I can configure a recurring heartbeat that publishes a pulse event on a regular interval so that the system maintains temporal continuity even when nothing else is happening.
- Endpoint: PUT `/scheduler/heartbeat`
- Config: interval_minutes (default 15), enabled, quiet_hours_override
- Publishes: heartbeat pulse event to bus, optionally fires webhook to wake agent
- LOD 0: "Pulse #47, room quiet, Bucket absent 22min"
- LOD 1: current sensor summary + time since last human message + time since last agent wake + pending scheduled tasks

**SC-02: Agent self-scheduling**
As the prime agent (via n8n tool), I can schedule a future wake-up so that I can ask to be woken at a specific time or after a specific interval.
- Endpoint: POST `/scheduler/task`
- Payload: `{ "wake_at": "2026-02-28T08:00:00", "reason": "Morning check-in", "context": "Bucket asked for a sunrise report", "priority": "routine" }`
- Or interval-based: `{ "wake_in_minutes": 30, "reason": "Check if motion settled", "context": "Motion spike at 22:41, want to follow up" }`
- Returns: task_id for cancellation or modification
- On trigger: publishes scheduled_wake event to bus, fires n8n webhook

**SC-03: Agent cancels or modifies scheduled task**
As the prime agent (via n8n tool), I can cancel or modify a task I previously scheduled so that I'm not woken for reasons that are no longer relevant.
- Endpoint: DELETE `/scheduler/task/{task_id}` or PUT `/scheduler/task/{task_id}`
- Use case: agent scheduled "check if Bucket returns in 30min" but Bucket came back in 10min, cancel the task
- Cancellation published as event: `[22:51] [scheduler] Cancelled: "Check if Bucket returns" (reason: Bucket returned)`

**SC-04: Recurring scheduled tasks**
As the prime agent or Bucket, I can schedule recurring tasks so that regular duties happen without manual triggering.
- Endpoint: POST `/scheduler/task` with `"recurrence": "daily"` or `"cron": "0 8 * * *"`
- Examples:
  - "Morning briefing at 8 AM" — agent wakes, summarizes overnight events, sends Telegram
  - "End of day summary at 10 PM" — agent reviews the day's activity
  - "Hourly room check" — lightweight pulse that logs room state
- Each recurrence is a separate event, separately logged

**SC-05: View scheduled tasks**
As the prime agent or Bucket, I can see all pending scheduled tasks so that I know what's coming.
- Endpoint: GET `/scheduler/tasks`
- Returns: list of pending tasks with task_id, wake_at, reason, context, recurrence, created_by
- Available as agent tool and REST endpoint
- LOD 0 summary injected into agent wake-up context: "3 pending tasks: morning briefing in 6h, motion follow-up in 22min, hourly check in 8min"

**SC-06: Scheduled wake event**
As the scheduler, I publish a scheduled_wake event when a task fires so that the wake is part of the unified event stream and traceable.
- Event: source=scheduler, type=scheduled_wake
- LOD 0: "Scheduled wake: Morning briefing"
- LOD 1: original task payload (reason, context, who scheduled it, when it was scheduled)
- LOD 2: full task history (created, modified, any prior cancellations of similar tasks)
- Fires webhook to n8n for agent orchestration

**SC-07: Scheduler respects quiet hours**
As the scheduler, I suppress non-urgent scheduled wakes during quiet hours so that Bucket isn't disturbed.
- Routine tasks during quiet hours: deferred to quiet hours end, logged as deferred
- Urgent tasks: fire regardless
- Agent-scheduled tasks can override: `"ignore_quiet_hours": true`

**SC-08: Task expiry**
As the scheduler, I expire tasks that are no longer relevant so that stale wake-ups don't fire.
- Config: default_expiry_minutes (e.g., a "check if motion settled" task expires after 2 hours if not fired)
- Agent can set per-task: `"expires_in_minutes": 60`
- Expired tasks logged: `[01:15] [scheduler] Expired: "Check if motion settled" (scheduled 22:41, expired after 2h)`

---

### LLM Gateway

All Haiku calls in the bus go through a single abstraction layer. No direct API calls anywhere else in the codebase. This is the only place the Anthropic API key is used inside the bus.

**L-01: Abstracted LLM interface**
As a developer, all Haiku calls in the bus go through a single `llm_gateway` module so that the LLM is swappable, mockable, and every call is tracked.
- Interface: `gateway.complete(prompt, system, max_tokens, purpose)`
- `purpose` is a required string tag: "memory_curator", "event_assessment", etc.
- Returns: response text + token usage (prompt_tokens, completion_tokens)
- All calls are async with configurable timeout (default 30s)

**L-02: Per-call cost logging**
As Bucket, every Haiku call is logged to the bus as an event so that I can see exactly what the LLM is being used for and what it costs.
- Event: source=llm_gateway, type=llm_call
- LOD 0: `"Haiku call: memory_curator, 847 prompt / 203 completion, $0.0003"`
- LOD 1: purpose, model, token counts, cost, latency_ms, success/failure
- LOD 2: full prompt and response text (for debugging)
- Cost calculated at current Haiku rates, logged in dollars

**L-03: Rolling cost tracking**
As Bucket, I can see aggregate LLM spending over time so that I know if costs are trending up.
- Endpoint: GET `/llm/costs?period={hour|day|week}`
- Returns: total calls, total tokens (prompt + completion), total cost, breakdown by purpose
- Bus maintains a running tally in SQLite, updated on every call
- LOD 0 daily summary published as event at midnight: `"LLM daily: 47 calls, 23k tokens, $0.12"`

**L-04: Token budget limits**
As Bucket, I can set maximum token budgets so that runaway processes can't drain the API.
- Endpoint: GET/PUT `/llm/budget`
- Configurable limits:
  - `max_tokens_per_call`: hard cap on any single call (default 500 completion tokens)
  - `max_tokens_per_hour`: total tokens across all calls in a rolling hour (default 50k)
  - `max_tokens_per_day`: total tokens across all calls in a rolling day (default 500k)
  - `max_cost_per_day`: dollar cap (default $5.00)
- When a limit is hit: the call is rejected, logged as a budget_exceeded event, and the caller gets an error

**L-05: Circuit breaker**
As the bus service, I stop making Haiku calls when failures accumulate so that transient API issues don't cause cascading problems or wasted retries.
- States: CLOSED (normal) → OPEN (failures detected, calls rejected) → HALF-OPEN (testing recovery)
- Triggers to OPEN: 3 consecutive failures, or 5 failures in 5 minutes, or latency > 10s for 3 consecutive calls
- While OPEN: all calls immediately rejected with circuit_open error, logged as event
- HALF-OPEN: after 60 seconds, allow one test call. If it succeeds → CLOSED. If it fails → OPEN again.
- State changes logged: `"Circuit breaker OPENED: 3 consecutive timeouts"`, `"Circuit breaker CLOSED: recovery confirmed"`

**L-06: Rate limiting**
As the bus service, I enforce rate limits on Haiku calls so that bursts of sensor events don't generate a burst of API calls.
- Max calls per minute: configurable (default 5)
- Excess calls queued, not dropped (unless queue exceeds max depth)
- Queue depth limit: configurable (default 20). Beyond that, calls are dropped with event logged.

**L-07: Dry run mode**
As Bucket, I can put the LLM gateway in dry run mode so that I can test the bus without spending money.
- Endpoint: PUT `/llm/config` with `"dry_run": true`
- In dry run: calls are logged with the prompt and token estimate, but no actual API call is made
- Response is a stub: `"[DRY RUN] Would have called Haiku with ~847 tokens"`
- Useful for testing watcher → curator pipeline without cost

**L-08: Agent cost visibility**
As the prime agent, I can see the LLM cost summary in my wake-up context so that I'm aware of my own resource footprint and can adjust behavior accordingly.
- The gap summary (CO-05) includes a one-line LLM cost summary: "LLM since last wake: 4 calls, 3.2k tokens, $0.008"
- The daily cost summary event (from L-03) appears in the gap summary like any other event
- If the circuit breaker is OPEN or a budget limit has been hit, this is flagged in the gap summary: "⚠️ LLM budget: daily token limit 80% consumed" or "⚠️ Circuit breaker OPEN since 22:41"
- Purpose: the agent should know when it's expensive and when it's constrained. An agent that can see its own costs can make better decisions about when to use tools, how much to investigate, and when to conserve.

---

### Continuous Operation (No Sessions)

**CO-01: No session boundaries**
As the system, there are no session starts or ends. The event stream is one continuous timeline from the moment the bus starts until it stops.
- No session_id on events. Events are linked by timestamp, causal chains, and conversation threading.
- No "new session" triggered by restarts. If the bus restarts, it picks up from the last event in SQLite and continues.
- Agent context is built from the rolling chat history and gap summary, not from session-scoped memory.

**CO-02: Rolling chat history**
As n8n (building agent context), I retrieve the last N message pairs from the bus so that the agent always has recent conversational context regardless of restarts or time gaps.
- Endpoint: GET `/bus/chat?last=10`
- Returns: last 10 human_message + prime_agent_response pairs, chronological, stripped of sensor data (sensor data lives in the current snapshot, not in history)
- This replaces n8n's `memoryBufferWindow`. The bus owns the chat log. n8n reads it.
- Survives container restarts, reboots, workflow reimports — it's in SQLite.

**CO-03: Chat log includes Recall queries**
As n8n (after agent uses Recall), I publish the Recall query and results to the bus so that memory retrieval is part of the conversation record.
- Event: source=prime_agent, type=recall_query
- LOD 0: `"Recalled: 'majordomo legal personhood' → 3 results"`
- LOD 1: query text + result summaries + relevance scores
- LOD 2: full result texts
- These events are interleaved in the chat log at the point they occurred, so the agent's next instance can see what was searched and what came back.
- Endpoint GET `/bus/chat?last=10` includes recall_query events inline between the message pairs they occurred in.

**CO-04: Conversation threading**
As the bus, I link human messages to their agent responses so that conversation pairs are identifiable even in a continuous stream.
- Human message event gets an event_id
- Agent response event gets `parent_id` pointing to the human message
- Recall query events get `parent_id` pointing to the human message that triggered the agent call
- This creates conversation threads within the continuous stream without requiring sessions

**CO-05: Agent wake-up context assembly**
As n8n (building agent context), I assemble the agent's full context from bus data so that every wake-up is consistent regardless of what triggered it.
- Context package:
  1. Current sensor snapshot: GET `/bus/current` (latest sensor_reading at LOD 1)
  2. Rolling chat history: GET `/bus/chat?last=10` (last 10 pairs + inline recall queries)
  3. Gap summary: GET `/bus/summary?since={last_agent_response_timestamp}` (LOD 0 log of what happened since agent last spoke — includes watcher assessments, heartbeat pulses, memory decisions, LLM gateway events, and any agent-published observations/questions/tasks from prior wakes)
  4. Pending tasks: GET `/scheduler/tasks` (what's scheduled)
- This is the same regardless of whether the wake was triggered by human message, watcher event, scheduler, or heartbeat.
- The master prompt + this context package = the agent's full input.
- If the agent published observations or tasks during a previous heartbeat wake, those appear in the gap summary for the next wake — creating continuity of attention across activations.

**CO-06: Sensor data as bus current state**
As the sensor server, I push every reading to the bus, and the bus maintains a "current" snapshot so that any consumer can get the latest state without polling the sensor server directly.
- Sensor server: POST `/bus/event` with source=sensor on every cycle
- Bus maintains: `/bus/current` endpoint that returns the most recent sensor_reading at requested LOD
- n8n queries `/bus/current` instead of the sensor server's `/sensors`
- Single source of truth: the bus. Sensor server is a publisher, not a query target.

---

### n8n Integration

**N-01: Webhook for agent wake**
As n8n, I receive a webhook from the bus when the watcher determines the prime agent should wake so that I can run the agent workflow.
- Bus publishes watcher assessment with `trigger_wake: true`
- Bus fires webhook to n8n with event_id and summary
- n8n workflow: receive webhook → query bus for gap summary → build agent context → call Sonnet → publish response to bus → send to Telegram/chat

**N-02: Webhook for Haiku judgment**
As n8n, I receive a webhook from the bus when the watcher needs Haiku-level assessment (beyond rule-based) so that I can run a lightweight judgment workflow.
- Bus publishes watcher assessment with `needs_llm_assessment: true`
- n8n workflow: receive webhook → call Haiku with event context → publish assessment result back to bus → route based on Haiku's decision

**N-03: Query bus for agent context**
As n8n (building agent context), I query the bus for gap summary and current state so that the prime agent has appropriate context at wake-up.
- Call: GET `/bus/summary?since={last_wake}`
- Inject LOD 0 gap log + current sensor snapshot into agent prompt
- Agent can drill into specific events via tool calls to GET `/bus/event/{id}?lod=1`

**N-04: Publish agent response to bus**
As n8n (after agent response), I publish the prime agent's response to the bus so that it's part of the unified event stream and available to the memory curator.
- Call: POST `/bus/event` with source=prime_agent, type=response, full response at LOD 1-2

**N-05: Agent tool for bus queries**
As the prime agent, I have a tool that queries the bus so that I can investigate events that look interesting in my gap summary.
- Tool: `query_bus(event_id, lod)` or `query_bus(source, type, since, lod)`
- Exposed via n8n HTTP Request Tool on the agent node
- Agent controls its own token expenditure by choosing when and how deeply to investigate

**N-06: Agent tool for scheduling**
As the prime agent, I have a tool that creates, views, modifies, and cancels scheduled tasks so that I can manage my own wake-ups.
- Tools:
  - `schedule_wake(wake_at, reason, context, priority)` → POST `/scheduler/task`
  - `list_scheduled()` → GET `/scheduler/tasks`
  - `cancel_scheduled(task_id)` → DELETE `/scheduler/task/{task_id}`
- Exposed via n8n HTTP Request Tool on the agent node
- Use cases:
  - "Remind me to check the sensor logs tomorrow morning" → agent schedules 8 AM wake
  - "I'll follow up on that motion spike in 30 minutes" → agent schedules interval wake
  - "Cancel the morning briefing, Bucket said they're sleeping in" → agent cancels task

**N-07: Agent tool for publishing events**
As the prime agent, I have a tool that publishes self-initiated events (observations, questions, tasks, reflections) to the bus so that my noticing isn't limited to direct responses.
- Tool: `publish_event(type, summary, detail, priority)` → POST `/bus/event` with source=prime_agent
- Types: observation, question, task, reflection (see S-07)
- Exposed via n8n HTTP Request Tool on the agent node
- Use cases:
  - Heartbeat wakes agent → agent notices Bucket has been at desk for 6 hours → publishes observation → ops channel optionally notifies Bucket
  - Agent notices GPU has been hot for 3 consecutive wakes → publishes question: "Is something rendering on the GPU?"
  - Agent wants to remember to check something → publishes task for itself
- Routing: questions with priority=notable or higher trigger Telegram notification per O-01 config

---

### Observability

**O-01: Telegram ops channel**
As Bucket, I receive a filtered LOD 0 stream of watcher events on a dedicated Telegram channel so that I can see system activity at a glance on my phone.
- Format: emoji prefix + timestamp + summary
- 🟢 routine (logged only), 🟡 notable (queued), 🔴 urgent (waking agent or notifying)
- Per-trigger-type notification config:
  ```
  {
    "motion_threshold": "log_only",
    "person_state_change": "notify",
    "system_anomaly": "urgent_notify",
    "scheduled_wake": "notify",
    "memory_decision": "log_only",
    "llm_call": "log_only",
    "budget_exceeded": "urgent_notify",
    "circuit_breaker": "urgent_notify"
  }
  ```
- Configurable via: PUT `/config/telegram_ops`
- "log_only" = written to bus, not sent to Telegram
- "notify" = sent to Telegram ops channel
- "urgent_notify" = sent to Telegram ops channel + main chat

**O-02: Health endpoint**
As Bucket, I can check whether the bus service is running and healthy so that I know if the system is operational.
- Endpoint: GET `/health`
- Returns: uptime, event count, last event timestamp, watcher status, SQLite size, sensor server connectivity

**O-03: Dashboard query**
As Bucket (via browser), I can see a live view of the event stream so that I can monitor the system in real time.
- Endpoint: GET `/bus/live?lod=0` (SSE or WebSocket stream)
- Future: simple HTML dashboard served by the bus itself
- Not critical for MVP — Telegram ops channel covers this initially

---

### Data Management

**D-01: LOD-based retention**
As the bus service, I automatically prune old event data based on LOD level so that storage doesn't grow unbounded.
- LOD 0 (summaries): retained indefinitely (tiny)
- LOD 1 (context): retained 30 days
- LOD 2 (full detail): retained 7 days
- LOD 3 (raw): retained 24 hours
- Pruning runs daily on a scheduled job

**D-02: Event archival**
As the bus service, I archive notable/urgent events at full LOD before pruning so that significant events are preserved longer than routine ones.
- Events with priority=notable or priority=urgent: LOD 2 retained 90 days
- Events linked to stored memories: LOD 2 retained as long as the memory exists

**D-03: Export**
As Bucket, I can export the event log for a time range so that I can analyze it offline or back it up.
- Endpoint: GET `/bus/export?since={timestamp}&until={timestamp}&format={json|csv}`
- Includes all LODs for the requested range

---

### Configuration

**C-01: Watcher config**
Covered by W-08. All thresholds, cooldowns, and enable/disable flags.

**C-02: Subscriber default LODs**
As Bucket, I can set the default LOD for each subscriber with per-event-type overrides so that each consumer sees the right amount of detail without tool calls.
- Endpoint: GET/PUT `/config/subscribers`
- Schema:
  ```
  {
    "prime_agent": {
      "default_lod": 0,
      "overrides": {
        "person_state_change": 1,
        "system_anomaly": 2,
        "memory_decision": 1
      }
    },
    "telegram_ops": {
      "default_lod": 0,
      "overrides": {}
    },
    "logger": {
      "default_lod": 2,
      "overrides": {}
    }
  }
  ```
- When the bus assembles context for a subscriber (e.g., gap summary for prime_agent), it uses the subscriber's LOD config to determine how much detail each event includes
- Agent can request higher LOD via tool call; this is the *default* without asking

**C-03: Memory curator config**
As Bucket, I can adjust memory formation settings so that I can tune what gets remembered.
- Endpoint: GET/PUT `/config/memory`
- Settings: base_importance_threshold, decay_factor, max_per_exchange, urgent_override_threshold, enabled

**C-04: Webhook endpoints**
As Bucket, I can configure where the bus sends webhooks so that n8n integration works without hardcoding URLs.
- Endpoint: GET/PUT `/config/webhooks`
- Settings: agent_wake_url, haiku_assessment_url, telegram_ops_url

---

## MVP Scope

Phase 1 — the minimum system that replaces current architecture and proves the bus pattern:

1. Event store (SQLite, REST API, LOD 0-2)
2. Sensor server pushes to bus (bus serves `/bus/current`, replaces direct sensor polling)
3. Human messages published to bus (via n8n POST)
4. Agent responses published to bus (via n8n POST)
5. Rolling chat history endpoint (`/bus/chat?last=10`, replaces n8n memoryBufferWindow)
6. Rule-based watcher — MVP triggers only (motion threshold, person state change, system anomaly)
7. LLM Gateway with Haiku (abstracted, cost-logged, circuit breaker, token budgets)
8. Memory curator via LLM Gateway (replaces n8n Haiku curator node)
9. Scheduler with heartbeat and one-shot task support
10. Bus query endpoints (log, event detail, gap summary, current state, temporal context)
11. n8n webhook for agent wake (from watcher and scheduler)
12. Telegram ops channel (LOD 0 stream with per-trigger-type notification config)

Phase 2 — agent tools and deeper integration:

13. Agent tool for bus queries (drill into events at higher LOD)
14. Agent tool for scheduling (self-scheduled wakes)
15. Agent tool for publishing events (observations, questions, tasks, reflections)
16. Agent cost visibility in wake-up context (L-08)
17. Recall query logging to chat history (CO-03)
18. Non-conversation memory formation (notable events → memories without agent involvement)
19. Recurring scheduled tasks (daily briefing, hourly check)
20. Phase 2 watcher triggers (face recognition, brightness, unusual stillness, weather)
21. Watcher config endpoint (runtime threshold tuning)
22. Retention/pruning

Phase 3 — expansion:

23. Sub-agent support
24. Quiet hours (watcher + scheduler)
25. Task expiry and auto-cancellation
26. Conversation threading (parent_id chains)
27. Dashboard
28. Export
29. External system subscriptions
30. Agent self-editing of subscriber config

---

## Technical Constraints

- **Local only.** No cloud dependencies for the bus itself. SQLite, not Postgres. Local network, not external APIs (except Anthropic API for Haiku via LLM Gateway).
- **Single machine.** Bus, sensor server, and n8n all run on the same Windows box with the 4090.
- **Survivable restarts.** SQLite persists. Config persists. Scheduler persists. Chat history persists. Bus recovers cleanly after machine reboot and continues the same event stream.
- **No sessions.** One continuous timeline. No session_id. No session restarts. Rolling chat history keyed by timestamp and conversation threading, not session scope.
- **Low overhead.** The bus should add < 5% CPU overhead. Event writes are fast. Queries are indexed.
- **Haiku in the bus, Sonnet in n8n.** The bus runs Haiku for memory curation and (future) event assessment. All Haiku calls go through the LLM Gateway with cost logging, token budgets, and circuit breakers. Sonnet calls remain in n8n. The bus never calls Sonnet.
- **n8n reads from the bus.** n8n no longer owns chat history or sensor polling. It queries the bus for chat history, current sensor state, gap summaries, and scheduled tasks. It still owns agent orchestration and Telegram integration.
- **Sensor server pushes to bus.** The sensor server publishes every reading to the bus via POST. The bus maintains current state. All consumers query the bus, not the sensor server.

---

## Phase 1 Acceptance Tests

These tests prove the MVP works end-to-end. Run in order.

**T-01: Rolling chat history survives restart**
- Send 3 messages via chat widget, get 3 agent responses
- Restart the bus service
- Query: GET `/bus/chat?last=10`
- Expected: all 3 conversation pairs returned, chronological, intact
- Proves: the foundational persistence problem is solved

**T-02: Agent can see its own wake history**
- After several agent interactions
- Query: GET `/bus/log?type=response&since=yesterday&lod=0`
- Expected: chronological list of all agent responses with timestamps
- Proves: event publishing and querying work

**T-03: Watcher fires and is visible**
- Generate motion above threshold (wave at camera)
- Query: GET `/bus/log?source=watcher&since=5min_ago&lod=0`
- Expected: motion_threshold assessment event with summary
- Proves: sensor → bus → watcher pipeline works

**T-04: Causal chain traces trigger to response**
- Watcher fires → agent wakes → agent responds
- Query: GET `/bus/chain/{agent_response_event_id}`
- Expected: sensor_reading → watcher_assessment → agent_wake → agent_response
- Proves: causal chain linking works

**T-05: Gap summary covers the blind spots**
- Let system run for 30 minutes without messaging the agent
- Wake agent (send a message)
- Check agent context: the gap summary should show watcher events, heartbeat pulses, and sensor state changes from the 30 minute gap
- Proves: gap summary generation works (critical for continuity)

**T-06: LOD drilling works**
- Query: GET `/bus/log?lod=0` → see "Motion spike 18.2"
- Query: GET `/bus/event/{that_id}?lod=1` → see full watcher assessment with thresholds and baseline
- Query: GET `/bus/event/{that_id}?lod=2` → see full sensor context at time of trigger
- Proves: LOD system works as designed

**T-07: LLM Gateway cost tracking**
- Memory curator runs on several exchanges
- Query: GET `/llm/costs?period=day`
- Expected: total calls, total tokens, total cost in dollars, breakdown by purpose
- Proves: cost visibility is working

**T-08: Circuit breaker activates**
- Temporarily break Anthropic API access (invalid key or network block)
- Trigger memory curator evaluation
- Expected: 3 failures → circuit breaker OPENS → subsequent calls rejected immediately → bus event logged: "Circuit breaker OPENED"
- Restore API access → after 60s, circuit breaker tests → CLOSES
- Proves: circuit breaker protects against cascading failures

**T-09: Heartbeat fires on schedule**
- Set heartbeat interval to 2 minutes (for testing)
- Wait 5 minutes
- Query: GET `/bus/log?source=heartbeat&lod=0`
- Expected: 2-3 pulse events with sensor summaries
- Proves: scheduler and heartbeat work

---

## Open Questions

1. **~~Should the memory curator's Haiku calls happen inside the bus service or be delegated to n8n via webhook?~~** Resolved: Haiku runs directly in the bus Python service. Abstracted behind a cost-tracked interface with circuit breakers. See LLM Gateway section.

2. **~~How does the bus get current weather/AQI data?~~** Resolved: Sensor server pushes all data (including weather) to the bus. Bus is the single source of truth.

3. **~~Should the bus serve the current sensor snapshot?~~** Resolved: Yes. Sensor server pushes to bus. Bus serves current state. n8n queries the bus, not the sensor server directly.

4. **~~What's the session boundary?~~** Resolved: There is no session boundary. One continuous stream. No session restarts. Rolling chat history. The system runs until it stops.

5. **~~How does the prime agent's existing memory system (vector store + Recall tool) integrate?~~** Resolved: Recall stays in n8n as a tool in the master prompt. When the agent queries Recall, the query and results are logged to the bus as events and appended to the chat log (CO-03). The bus does not own the vector store — it feeds it via the memory curator.

---

## Design Notes

**Assumption-based clarification (prompt-level, not architecture).** Rather than building a tool for the agent to ask clarifying questions (which doubles LLM calls), add to the system prompt: "If a message is ambiguous, don't cover every interpretation. State your assumption and respond to that. 'I'm reading this as X — if you meant Y, say so.' One interpretation, stated clearly, corrected if wrong." This is a v10 prompt edit, not a bus feature.

**Agent should have opinions about its own resource constraints.** The LLM Gateway cost visibility (L-08) and budget limits (L-04) exist so the agent can be a responsible consumer of its own resources. When the agent can see "daily budget 80% consumed" in its gap summary, it can choose to conserve — fewer tool calls, less investigation, shorter responses. This is self-regulation, not external control.

**The bus is the nervous system, not the brain.** The bus handles data flow, not decision-making. It stores, routes, and serves events. The agent (via n8n) makes decisions. The watcher applies rules. The memory curator evaluates significance. But the bus itself is a pipe with a database, not an AI.
