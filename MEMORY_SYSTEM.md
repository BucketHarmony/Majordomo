# Majordomo Memory System

How agents form, store, and recall long-term memories.

---

## Overview

The memory system has two tiers:

1. **Automatic curation** -- the Memory Curator evaluates every agent response and decides whether the conversation is worth remembering. Uses Haiku via the LLM Gateway.
2. **Agent-initiated storage** -- agents can explicitly save memories via the `Remember` tool, bypassing the curator entirely.

All memories are embedded as vectors and stored in Qdrant for semantic search. Every decision (store or skip) is also logged as an event on the bus for auditability.

---

## Architecture

```
Human message  -->  Agent response  -->  Memory Curator
                                             |
                                     Haiku evaluates importance
                                             |
                                    importance >= threshold?
                                        /          \
                                      YES            NO
                                       |              |
                              Embed via Ollama    Log "no memory"
                              Store in Qdrant     event to bus
                              Log decision to bus
```

### Key Files

| File | Purpose |
|------|---------|
| `bus/src/majordomo_bus/memory_curator/curator.py` | Core logic: event subscription, Haiku evaluation, threshold decisions |
| `bus/src/majordomo_bus/memory_curator/memory_writer.py` | Ollama embedding, Qdrant storage, hybrid search |
| `bus/src/majordomo_bus/memory_curator/prompts.py` | Haiku system/user prompt templates |
| `bus/src/majordomo_bus/routes/memory_routes.py` | REST API: `/memory/search`, `/memory/status` |
| `bus/src/majordomo_bus/routes/tools_routes.py` | Agent tools: `/tools/remember` |
| `bus/tests/test_memory_curator.py` | Unit tests |

---

## How Memories Are Created

### Trigger

The curator subscribes to all bus events and filters for:
- `source = prime_agent`
- `type = response`

When a match fires, the curator fetches the parent human message via `parent_id`, assembling a conversation pair.

### Haiku Evaluation

The curator sends the conversation pair plus environmental context to Haiku:

**Inputs assembled:**
- Human message text (from parent event, LOD 1)
- Agent response text (from triggering event)
- Current sensor context (`GET /bus/current` at LOD 1)
- Recent event summary (last 30 minutes via `GET /bus/summary`)

**Expected Haiku output:**
```json
{
  "importance": 7,
  "should_store": true,
  "reasoning": "User expressed a personal preference",
  "memory_text": "Bucket prefers working from his desk in the afternoons",
  "tags": {
    "who_present": "Bucket",
    "time_of_day": "afternoon",
    "setting": "desk",
    "mood": "relaxed"
  }
}
```

### Adaptive Threshold

The curator uses a rising threshold that makes it progressively harder to store memories throughout the day:

```
effective_threshold = base_threshold + (memories_today * decay_factor)
```

| Memories stored today | Effective threshold (defaults) |
|----------------------|-------------------------------|
| 0 | 3.0 |
| 2 | 4.0 |
| 5 | 5.5 |
| 10 | 8.0 |

**Urgent override:** Importance >= 9.0 always stores, regardless of threshold.

The daily counter resets at UTC midnight.

### Storage Pipeline

When a memory passes the threshold:

1. **Embed** -- POST to Ollama (`nomic-embed-text` model) to get a 768-dimensional vector
2. **Store** -- Upsert to Qdrant collection `agent_memories` with the vector, content text, and metadata
3. **Log** -- Publish a `memory_decision` event to the bus

When a memory is rejected, only step 3 fires (with `should_store: false`).

---

## How Memories Are Recalled

### Hybrid Search

`GET /memory/search?q={query}&limit=5&threshold=0.0`

The search combines two strategies:

1. **Semantic search** -- Embeds the query via Ollama, searches Qdrant by cosine similarity
2. **Keyword search** -- Uses Qdrant's text payload index for exact phrase matches

Results are merged:
- Keyword matches not found semantically are boosted to score 1.0
- Keyword matches already in semantic results get +0.15 score bump (capped at 1.0)
- Final results sorted by score, top `limit` returned

### Agent Tools

Agents interact with memory through two n8n tools:

**Recall_Memory** (read) -- Calls `GET /memory/search?q={query}`. Returns matching memories with content, metadata, and similarity scores. Agents use this to contextualize their responses.

**Remember** (write) -- Calls `POST /tools/remember`. Writes directly to Qdrant, bypassing the curator pipeline entirely. Use case: an agent proactively decides something is worth remembering without waiting for the curator to evaluate it.

### Status Check

`GET /memory/status` -- Returns whether Qdrant is available and the collection name. Useful for health checks.

---

## What Gets Stored in Qdrant

Each memory point contains:

| Field | Content |
|-------|---------|
| **Point ID** | Millisecond timestamp (matches n8n convention) |
| **Vector** | 768-dim embedding from `nomic-embed-text` |
| **content** | Memory text (max ~80 words, written by Haiku) |
| **metadata.timestamp** | ISO-8601 creation time |
| **metadata.importance** | 1-10 score from Haiku |
| **metadata.source** | `agent_memory` |
| **metadata.agent_id** | Which agent's conversation triggered the memory |
| **metadata.tags** | `who_present`, `time_of_day`, `setting`, `mood` |

---

## What Gets Logged to the Bus

Every evaluation produces a `memory_decision` event:

| LOD | Content |
|-----|---------|
| **0** | `"Stored: Bucket prefers desk (importance 7)"` or `"No memory formed"` |
| **1** | JSON: importance, reasoning, tags, effective threshold, daily count, Qdrant point ID |
| **2** | Full input context: human message, agent response, sensor data, raw Haiku response |

The event's `parent_id` links back to the agent response, which in turn links to the human message -- full causal chain for auditing.

---

## Configuration

### Runtime Config (SQLite)

Readable/writable via `GET/PUT /config/memory`. Changes take effect on the next evaluation without restart.

```json
{
  "base_importance_threshold": 3.0,
  "decay_factor": 0.5,
  "max_per_exchange": 2,
  "urgent_override_threshold": 9.0,
  "enabled": true
}
```

Setting `enabled: false` disables the curator instantly. Events still flow, memories just stop being evaluated.

### Environment Variables

| Variable | Default | Purpose |
|----------|---------|---------|
| `OLLAMA_URL` | `http://localhost:11434` | Embedding service |
| `QDRANT_URL` | `http://localhost:6333` | Vector database |
| `QDRANT_COLLECTION` | `agent_memories` | Collection name |
| `EMBEDDING_MODEL` | `nomic-embed-text` | Ollama embedding model |
| `MEMORY_VECTOR_SIZE` | `768` | Vector dimension |

---

## Example: Full Memory Lifecycle

```
1. Human posts: "I prefer working from my desk"
   --> Bus event: source=human, type=message, id=msg_001

2. Agent responds: "Got it, I'll keep that in mind"
   --> Bus event: source=prime_agent, type=response, parent_id=msg_001, id=resp_001
   --> Curator subscription fires

3. Curator evaluates the pair
   - Fetches sensor context (desk detected, afternoon)
   - Calls Haiku via LLM Gateway
   - Haiku returns: importance=7, should_store=true
   - Threshold check: 7 > 3.0 (0 memories today) --> STORE

4. Memory stored
   - Ollama embeds "Bucket prefers working from desk" --> [768-dim vector]
   - Qdrant upsert with metadata (tags, importance, agent_id)
   - Bus event: memory_decision, LOD 0 = "Stored: Bucket prefers desk (importance 7)"

5. Later, agent recalls
   - Tool call: Recall_Memory("desk preferences")
   - GET /memory/search?q=desk+preferences
   - Hybrid search returns: "Bucket prefers working from desk" (score 0.92)
   - Agent uses this to contextualize its next response
```

---

## Design Rationale

**Why two stores (Qdrant + SQLite)?** SQLite logs the decision audit trail as events. Qdrant provides fast vector similarity search. Different access patterns, different storage engines.

**Why adaptive thresholds?** Prevents the vector store from filling with low-value observations. Early memories in a day pass easily; later ones must be more important. Urgent items (9+) always get through.

**Why hybrid search?** Pure semantic search can miss exact keyword matches due to embedding drift. Pure keyword search misses conceptually similar memories. The merge catches both.

**Why allow agents to bypass the curator?** The curator evaluates conversations after the fact -- it's careful but slow (requires a Haiku call). The `Remember` tool lets agents make proactive decisions to save observations immediately when they recognize something worth keeping.

**Why Haiku and not Sonnet?** Cost and speed. The curator fires on every agent response. Haiku is cheap enough to run at high volume. Sonnet stays in n8n for the actual agent orchestration where quality matters most.
