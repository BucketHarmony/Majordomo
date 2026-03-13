# Robot Integration Guide — Majordomo Event Bus

## What We Have

### The Bus in 30 Seconds

Single-process Python/FastAPI service, SQLite-backed. One continuous event timeline — no sessions. Events have source, type, priority, causal chains via `parent_id`, and a multi-LOD data system (summary string at LOD 0, structured JSON at LOD 1-3). REST API for publish and query. Internal pub/sub for watcher triggers and notifications. No auth (trusted local network).

### Event Model

Every event carries:

| Field | Type | Purpose |
|-------|------|---------|
| `id` | UUID | Unique identifier |
| `timestamp` | ISO-8601 UTC | When it happened |
| `source` | Enum | Who created it |
| `type` | Enum | What kind of event |
| `parent_id` | UUID or null | Causal chain link |
| `priority` | routine/notable/urgent | Importance level |
| `camera` | string or null | Which sensor/camera (new in v7) |
| `snapshot_url` | URL or null | Associated image/artifact |
| `trigger` | string or null | What initiated the chain |
| `lod_0` | string | Human-readable summary |
| `lod_1` | JSON | Structured data |
| `lod_2` | JSON | Full detail |
| `lod_3` | JSON | Raw dump |

### Current Sources and Types

**Sources:** `sensor`, `human`, `prime_agent`, `watcher`, `memory_curator`, `heartbeat`, `scheduler`, `llm_gateway`

**Types:** `sensor_reading`, `message`, `response`, `assessment`, `memory_decision`, `pulse`, `scheduled_wake`, `llm_call`, `observation`, `question`, `task`, `reflection`, `recall_query`

### API Surface for Robots

**Publish:**
- `POST /bus/event` — Primary ingestion. Send `EventCreate` JSON body.

**Query:**
- `GET /bus/current?camera=X` — Latest reading from one camera/robot
- `GET /bus/current/all` — Latest readings from all cameras, keyed by name
- `GET /bus/log?source=X&type=Y&order=desc&limit=N` — Filtered event history
- `GET /bus/search?q=keyword` — Full-text search across events
- `GET /bus/summary?since=ISO` — Aggregate counts + notable events since timestamp
- `GET /bus/chain/{event_id}` — Walk causal chain

**Schedule:**
- `POST /scheduler/task` — Create one-shot or recurring task
- `GET /scheduler/tasks` — List pending tasks

**Agent context (used by n8n):**
- `POST /bus/agent-context` — Returns sensor state (all cameras), chat history, gap summary, tasks, memories

### Push Mechanisms

- **Watcher webhooks** — When a trigger fires with `trigger_wake: true`, bus POSTs to n8n webhook URL. This is how the agent wakes up.
- **Telegram/Discord notifications** — Routed by event source/type/priority via config.
- **No WebSocket or SSE.** External clients poll.

### Watcher Triggers (Existing)

| Trigger | Fires When | Config |
|---------|-----------|--------|
| `motion_threshold` | Motion exceeds N times baseline | threshold, cooldown |
| `person_state_change` | Person enters or leaves room | debounce |
| `system_anomaly` | GPU temp, CPU, or memory exceeds threshold | per-metric thresholds, cooldown |

Triggers evaluate every incoming `sensor_reading` event. They're independent — each event runs through all triggers. The `camera` field doesn't filter triggers, so a robot sensor event goes through the same pipeline.

---

## Architecture Options for Robots

### Option A: Robot as Sensor Source (Simplest)

Robot publishes `sensor_reading` events with a unique `camera` identifier. Uses the same path as webcam/oakd.

```
Robot → POST /bus/event (source=sensor, camera=turtlebot_01)
        → Watcher evaluates triggers
        → Agent sees robot in sensory field via /bus/current/all
```

**Pros:** Zero bus changes. Works today. Agent sees robot data alongside room cameras.
**Cons:** Robot is "just another camera." No distinct identity in the event model. No command channel.

**Best for:** Passive telemetry robots, environmental sensors, mobile cameras.

### Option B: Robot as New Source (Recommended for Active Robots)

Add `ROBOT` to `EventSource` enum. Robot publishes with `source=robot`. Use `camera` field as `robot_id`.

```python
# New source
class EventSource(str, enum.Enum):
    ...
    ROBOT = "robot"

# New types (optional)
class EventType(str, enum.Enum):
    ...
    ROBOT_STATUS = "robot_status"      # Periodic telemetry
    ROBOT_ACTION = "robot_action"      # Started/completed action
    COMMAND = "command"                 # Agent → robot directive
```

**Pros:** Clean separation. Can filter by source. Watcher can have robot-specific triggers. Agent prompt can have a dedicated "Robots:" section distinct from "Room:".
**Cons:** Requires bus code changes (enum additions, prompt updates).

**Best for:** Robots that take actions, receive commands, have distinct identity.

### Option C: Dedicated Robot API (Most Capable)

Add `/robot/*` route group with robot-specific endpoints:

```
POST /robot/{robot_id}/status       — Publish telemetry
POST /robot/{robot_id}/action       — Report action start/complete
GET  /robot/{robot_id}/commands     — Poll for pending commands (filtered, efficient)
POST /robot/{robot_id}/register     — Announce robot to bus
GET  /robot/all                     — List all known robots + last status
```

These would be thin wrappers around `EventStore.publish()` and `EventStore.get_log()` with robot-specific schemas and convenience logic.

**Pros:** Clean robot API. Efficient command polling (no client-side filtering). Self-documenting. Could add robot registry.
**Cons:** More code to maintain. Another route file. Risk of duplicating core bus functionality.

**Best for:** Multiple robots, complex command/control, fleet management.

---

## Command Pattern: Agent → Robot

The bus has no RPC. Commands must use the event-based pattern:

### Publish-and-Poll

```
1. Agent publishes command event:
   POST /bus/event {source: prime_agent, type: command, lod_1: {robot_id: "X", action: "go_to", target: "kitchen"}}

2. Robot polls for commands:
   GET /bus/log?type=command&order=desc&limit=10&since=<last_check>

3. Robot filters for its own commands (by robot_id in lod_1)

4. Robot executes, then publishes completion:
   POST /bus/event {source: robot, type: robot_action, parent_id: <command_id>, lod_1: {status: "complete"}}
```

### Gaps in This Pattern

1. **No delivery guarantee.** If robot is offline when command is published, it might miss it (unless it tracks `since` timestamp and catches up).
2. **No acknowledgment protocol.** Agent doesn't know if robot received the command. Robot must publish an "ack" event.
3. **Polling inefficiency.** Robot must poll frequently for low-latency commands.
4. **No command expiry.** Stale commands persist. Robot must check timestamps and ignore old ones.

### Recommended: Command Lifecycle

Define a command lifecycle using event chains:

```
command (agent)  →  command_ack (robot)  →  robot_action (robot, status=running)  →  robot_action (robot, status=complete/failed)
       ↑ parent_id links ↑
```

The `parent_id` chain lets you trace: "agent told robot to go to kitchen → robot acknowledged → robot started moving → robot arrived."

---

## Subscription / Real-Time Push

### Current State

External clients must poll. No WebSocket, SSE, or message queue.

### Options for Real-Time Robot Updates

**Option 1: SSE endpoint (lightweight, recommended)**

Add `GET /bus/stream` endpoint using Server-Sent Events. Robots connect once and receive events as they're published.

```python
@router.get("/stream")
async def event_stream(
    source: str | None = None,
    type: str | None = None,
):
    async def generate():
        queue = asyncio.Queue()
        async def on_event(event):
            if source and event.source.value != source:
                return
            if type and event.type.value != type:
                return
            await queue.put(event)

        store.subscribe(on_event)
        try:
            while True:
                event = await queue.get()
                yield f"data: {event.model_dump_json()}\n\n"
        finally:
            store._subscribers.remove(on_event)

    return StreamingResponse(generate(), media_type="text/event-stream")
```

**Pros:** Simple. Uses existing pub/sub. No new dependencies. Standard SSE — works with any HTTP client.
**Cons:** One TCP connection per subscriber. Single-process limitation on concurrent connections.

**Option 2: WebSocket (bidirectional)**

More complex but allows robots to both receive events and send status updates over one connection.

**Pros:** Bidirectional. Lower overhead than SSE + separate POST.
**Cons:** More code. Reconnection logic. FastAPI WebSocket support is fine but adds complexity.

**Option 3: Keep polling, add long-poll**

Add `GET /bus/log?wait=true&since=<ts>` that holds the connection open until a new event arrives (long polling).

**Pros:** No new protocol. Works with existing HTTP clients.
**Cons:** Hacky. Ties up connections. Timeout management.

**Recommendation:** Start with polling (it works), add SSE when latency matters.

---

## What Needs to Change for Multi-Robot Support

### Already Done (v7)
- `camera` field on all events (persisted, indexed, queryable)
- `GET /bus/current/all` returns per-camera latest state
- `GET /bus/current?camera=X` filters by camera
- `POST /bus/agent-context` returns `current_cameras` dict
- n8n Build Agent Prompt renders multi-camera room line

### Gaps to Fill

#### 1. No `ROBOT` source type
**Impact:** Robots must publish as `source=sensor`. Can't distinguish robot events from room sensors in queries or watcher routing.
**Fix:** Add `ROBOT = "robot"` to `EventSource` enum. No migration needed — source is a TEXT column.

#### 2. No `command` or `robot_action` event types
**Impact:** No standard way to represent agent→robot directives or robot action lifecycle.
**Fix:** Add to `EventType` enum. Use `command` for agent directives, `robot_status` for telemetry, `robot_action` for action lifecycle.

#### 3. No command acknowledgment or delivery tracking
**Impact:** Agent publishes a command, has no way to know if robot received it.
**Fix (minimal):** Convention — robots publish `command_ack` event with `parent_id` pointing to command. Agent can check chain.
**Fix (better):** Add `/robot/{id}/commands` endpoint that returns unacknowledged commands, marks them delivered on read.

#### 4. No robot registry
**Impact:** No way to know what robots are connected, their capabilities, or last-seen time.
**Fix:** Add `robot_registry` table or use config store. Robots register on startup, update heartbeat. Stale robots detected by timeout.

#### 5. No real-time push to robots
**Impact:** Robots must poll for commands. Adds latency (1-5s depending on poll interval).
**Fix:** Add SSE endpoint (see above). Or accept polling latency — for most robot commands, 2s delay is fine.

#### 6. Watcher triggers are sensor-centric
**Impact:** Trigger `evaluate()` receives all sensor events but has no robot-aware filtering.
**Fix:** Triggers can already check `event.camera` or `event.lod_1` fields. Add robot-specific triggers (battery, stuck, collision) to `watcher/triggers/`.

#### 7. Agent prompt only shows "Room:" line
**Impact:** Robot state would render as just another camera in the room line.
**Fix:** Update Build Agent Prompt to have separate "Robots:" section when `source=robot` cameras are present.

#### 8. No action timeout/expiry
**Impact:** If robot starts an action and crashes, no one notices the action never completed.
**Fix:** Add expected_duration to command events. Watcher trigger detects stale in-progress actions.

#### 9. `get_current_all()` fetches last 20 events
**Impact:** With many robots + cameras posting frequently, 20 events might not cover all sources.
**Fix:** Increase limit or use `GROUP BY camera` SQL query instead of Python deduplication.

---

## Recommended LOD Schema for Robots

### Telemetry (sensor_reading or robot_status)

```
LOD 0: "turtlebot_01: idle at kitchen, battery 72%, no obstacles"
LOD 1: {
    "robot_id": "turtlebot_01",
    "state": "idle",                  // idle, moving, executing, charging, error
    "pose": {"x": 2.1, "y": 3.4, "theta": 1.57},
    "battery_percent": 72,
    "velocity": {"linear": 0.0, "angular": 0.0},
    "obstacle_distance_mm": 1500,
    "person_count": 0,
    "current_action": null
}
LOD 2: {
    "lidar_summary": {"min_distance": 450, "sector_count": 360},
    "camera_frame_url": "http://robot:8080/frame/latest",
    "joint_states": {...},
    "diagnostics": {"motor_temp": 42, "wifi_rssi": -55}
}
LOD 3: {
    "raw_lidar_scan": [450, 452, 448, ...],
    "raw_imu": {"accel": [...], "gyro": [...]},
    "raw_odometry": {...}
}
```

### Action Events (robot_action)

```
LOD 0: "turtlebot_01: navigating to kitchen (started)"
LOD 1: {
    "robot_id": "turtlebot_01",
    "action": "navigate",
    "target": "kitchen",
    "status": "running",             // queued, running, complete, failed, cancelled
    "started_at": "2026-03-03T22:00:00Z",
    "expected_duration_s": 30
}
```

### Commands (command)

```
LOD 0: "Go to kitchen and check if lights are on"
LOD 1: {
    "robot_id": "turtlebot_01",
    "action": "navigate",
    "target": "kitchen",
    "parameters": {"check_lights": true},
    "timeout_s": 60,
    "priority": "routine"
}
```

---

## Watcher Triggers for Robots

Triggers to add in `watcher/triggers/`:

| Trigger | Fires When | Priority |
|---------|-----------|----------|
| `robot_battery_low` | Battery below threshold (20%) | urgent |
| `robot_battery_critical` | Battery below 5% | urgent |
| `robot_stuck` | Same pose for >N seconds while action running | notable |
| `robot_offline` | No telemetry for >N seconds | urgent |
| `robot_collision` | Obstacle distance below safety threshold | urgent |
| `robot_action_timeout` | Action running longer than expected_duration | notable |
| `robot_error` | Robot publishes error state | notable |

These all follow the existing `BaseTrigger` interface — implement `evaluate()`, return assessment dict or None.

---

## Multi-Robot Fleet Considerations

### Robot Identity

Use `camera` field as robot ID. It's already indexed, queryable, and integrated into `get_current_all()`. Naming convention: `robot_<name>` (e.g., `robot_turtlebot`, `robot_arm`, `robot_drone`).

### Discovery

Without a registry, use convention: `GET /bus/current/all` shows all active sensors/robots. Filter by naming convention. Consider adding a `/robot/all` convenience endpoint.

### Coordination

The bus is a shared timeline. Multiple robots see each other's state via `/bus/current/all`. Agent can coordinate by publishing commands referencing multiple robots. No built-in locking or resource arbitration — that's the agent's job.

### Scalability

Current architecture handles 200ms sensor intervals from a few sources comfortably. At 10+ robots posting at 1Hz, that's 10 events/second — SQLite handles this fine. At 50+ robots or sub-100ms intervals, consider:
- Batching (aggregate N readings into one event)
- Separate fast-path table for latest-state (avoid scanning event log)
- Rate limiting per robot

---

## Quick Start: Minimal Robot Client

```python
"""Minimal Majordomo robot client."""
import asyncio
import httpx

BUS_URL = "http://localhost:8300"
ROBOT_ID = "my_robot"

async def publish_status(client, state):
    await client.post(f"{BUS_URL}/bus/event", json={
        "source": "sensor",
        "type": "sensor_reading",
        "camera": ROBOT_ID,
        "lod_0": f"{ROBOT_ID}: {state['status']}, battery {state['battery']}%",
        "lod_1": state,
    })

async def check_commands(client, since):
    resp = await client.get(f"{BUS_URL}/bus/log", params={
        "type": "task",
        "since": since,
        "order": "asc",
        "limit": 50,
        "lod": 1,
    })
    return [e for e in resp.json() if e.get("data", {}).get("robot_id") == ROBOT_ID]

async def ack_command(client, command_id):
    await client.post(f"{BUS_URL}/bus/event", json={
        "source": "sensor",
        "type": "observation",
        "camera": ROBOT_ID,
        "parent_id": command_id,
        "lod_0": f"{ROBOT_ID}: acknowledged command {command_id[:8]}",
        "lod_1": {"status": "ack", "command_id": command_id},
    })

async def main():
    async with httpx.AsyncClient() as client:
        since = "2000-01-01T00:00:00Z"
        while True:
            # Publish telemetry
            await publish_status(client, get_robot_state())

            # Check for commands
            commands = await check_commands(client, since)
            for cmd in commands:
                await ack_command(client, cmd["id"])
                await execute(cmd["data"])
                since = cmd["timestamp"]

            await asyncio.sleep(1.0)
```

---

## Summary: What to Build, In What Order

### Phase 1 — Works Today (no bus changes)
- Robot publishes as `source=sensor`, `camera=robot_id`
- Robot polls `/bus/log?type=task` for commands
- Agent sees robot in multi-camera sensory field
- Use existing watcher triggers (motion, person_count still relevant)

### Phase 2 — Small Bus Changes
- Add `ROBOT` source, `command`/`robot_status`/`robot_action` types to enums
- Add robot-specific watcher triggers (battery, stuck, offline)
- Update Build Agent Prompt to render "Robots:" section separately from "Room:"
- Increase `get_current_all()` limit from 20 to 50

### Phase 3 — Dedicated Robot Support
- Add `/robot/*` route group with command queue, registry, status
- Add SSE endpoint for real-time event push
- Add command lifecycle tracking (ack, timeout, retry)
- Add robot registration and heartbeat
