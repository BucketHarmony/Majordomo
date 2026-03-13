# Majordomo — Lessons Learned

## Architecture

### One Queue Solves Many Problems
The wake queue started as GPU contention prevention. It also prevents chat memory contamination, provides clean agent serialization, and gives a natural point to implement timeout-based health checks. Simple primitives with compound benefits.

### Bus-as-Truth Eliminates an Entire Class of Bugs
No "which system has the latest state?" questions. No sync issues. One timeline, one query API. Every event has `parent_id` for causal chains, multi-LOD data, and typed sources/types.

### LOD (Level of Detail) is Worth the Complexity
Storing summary/structured/full/raw versions of every event means consumers ask for what they need. Dashboard gets LOD-0 summaries, agents get LOD-1 structured data, debugging gets LOD-2/3 full detail.

---

## Operations

### Match ALL Timeouts in the Chain
Bus client timeout, n8n execution timeout, Ollama inference timeout — if any one is shorter than the actual operation duration, you get silent failures that cascade. The bus httpx client had a 10s timeout while n8n workflows took 40-90s. Result: false "failed" errors, execution pileup, hours of stuck GPU jobs. Fix was trivial (match to `wake_timeout` 120s), but the failure mode was insidious.

### Pin Your Test Dependencies
pytest-asyncio 1.x broke every async test with `Runner.run() cannot be called from a running event loop`. Pin: `">=0.23,<1.0"`.

### respx Mock Decorator Intercepts Globally
`@respx.mock` intercepts ALL httpx traffic, including lifespan startup calls (e.g. Qdrant collection check). Use `async with respx.mock(assert_all_mocked=False)` context manager instead, wrapping both mock setup and `make_client`.

### Source Baked Into Docker Image
Bus source is not volume-mounted. Must `docker compose up -d --build bus` after every code change. Volume-mount would be faster iteration but less reproducible.

### n8n Execution Pileup
Even with wake queue serialization, if the bus HTTP POST times out and n8n already started the execution, the workflow keeps running. Next heartbeat fires another. Multiple concurrent Ollama requests pile up and all error after ~1 hour. Only fix for stuck executions: `docker restart n8n`. The stop API returns 404 on BusyBox-based containers.

---

## n8n Sharp Edges

- **CLI credential linking doesn't work.** `n8n import:workflow` silently ignores credential references. Must manually reassign in the UI.
- **MCP partial update API is broken.** Validates OK, fails on apply with "must NOT have additional properties." Workaround: direct REST API with raw `PUT /api/v1/workflows/{id}`.
- **REST API corrupts Unicode.** Writing jsCode via the API turns em-dashes (U+2014) into replacement characters (U+FFFD). Must use ASCII-only in injected code strings.
- **No clean execution stop on BusyBox.** `POST /api/v1/executions/{id}/stop` returns 404. Only option is `docker restart n8n`.
- **Credential management is per-node.** Each new tool node must be individually linked to the right credential in the UI.

---

## Local LLMs (Ollama + qwen3.5)

### MoE Models are the Sweet Spot for 24GB VRAM
qwen3.5:35b-a3b gives 35B parameter quality with only 3B active parameters per token. Fits comfortably on a 4090, responds in 40-90 seconds with tool calling.

### numCtx Matters Enormously
Default 2048 context was too small for tool schemas. 32768 is the working value. Symptoms of too-small context: truncated tool definitions, broken JSON in responses.

### Streaming Thinking Tags Need Patching
Ollama v0.9+ strips `<think>` into a separate `message.thinking` field. Custom patches to `@langchain/ollama` (`chat_models.cjs`, `utils.cjs`) were needed to reconstruct thinking tags for the dashboard display.

### Never Send Concurrent Requests to the Same Ollama Model
When two requests hit Ollama simultaneously, one returns `[TOOL_CALLS]` as raw text instead of structured `tool_calls`. This raw text gets saved into Postgres chat memory. The model copies the pattern from history, creating a self-reinforcing contamination loop. Fix requires changing the session key AND serializing all requests via the wake queue.

### Postgres Chat Memory Contamination
If contaminated `[TOOL_CALLS]` text enters Postgres history, clearing rows alone isn't enough — re-contamination happens on the next call if the model sees any remnant. Change the session key to get a clean slate.

---

## Multi-Agent Systems

### Observer > Participant for Quality Control
Vice as a passive observer is more effective than Vice as an active participant. It sees everything, critiques selectively, doesn't clog the conversation. The observer wake trigger (`wake_on: ["observer"]`) CC's the agent on all responses and agent_messages it's not party to.

### Loop Prevention Must Be Explicit
Three mechanisms working together:
1. Observers excluded when they are sender, target, or responder
2. Chain depth capped at 6
3. Cooldown of 10 seconds between agent fires

Without all three, you get infinite agent ping-pong.

### Agent Personality Requires Aggressive Prompting
Boda's project manager personality only works with extremely explicit system prompts that specifically tell it to use artifacts, broadcast to Discord, and initiate coordination. Subtle personality guidance gets ignored by local LLMs.

### Agent Tool Compliance is Unreliable
qwen3.5 frequently shortcuts by answering from available context rather than calling tools. When asked to "coordinate with Koda", Boda pulled data from the bus context window instead of using `Publish_Event` to send an `agent_message`. Multi-agent conversations often need manual orchestration.

---

## Docker / WSL2

### Volume Mount Instability
Intermittent "mkdir /run/desktop/mnt/host/e: file exists" errors break all host volume mounts. Only fix: `wsl --shutdown` then restart Docker Desktop. Unpredictable timing.

### Ollama GPU Passthrough
Must add `deploy.resources.reservations.devices` with nvidia driver to docker-compose. Without it, Ollama runs 100% CPU with no error or warning.

---

## By the Numbers

| Metric | Value |
|--------|-------|
| Tests | 188 (185 passing) |
| Agents | 4 (1 cloud, 3 local) |
| Active tools per agent | 4-8 |
| Webhook timeout | 120s (was 10s) |
| Model context window | 32768 (was 2048) |
| Max chain depth | 6 |
| Inter-agent cooldown | 10s |
| Cloud dependencies | 1 (Anthropic API for Domo) |
