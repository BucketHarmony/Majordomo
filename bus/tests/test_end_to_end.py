"""End-to-end integration tests — full multi-subsystem flows through the running app."""

from __future__ import annotations

import asyncio

import pytest

from majordomo_bus.config import Settings
from majordomo_bus.main import create_app, lifespan
from tests.helpers import make_client


@pytest.fixture
def settings(tmp_path):
    return Settings(
        db_path=str(tmp_path / "e2e.db"),
        anthropic_api_key="test-key",
        llm_dry_run=True,
        heartbeat_enabled=False,
    )


# ---------------------------------------------------------------------------
# E2E-01: Full sensor → watcher → assessment pipeline
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_sensor_to_watcher_assessment_pipeline(settings):
    """A single high-motion sensor event should trigger watcher assessment,
    which should be visible in the log, linked via parent_id to the sensor
    event, and included in the gap summary as a notable event."""
    async with make_client(settings) as client:
        # Publish a high-motion sensor reading
        r = await client.post("/bus/event", json={
            "source": "sensor",
            "type": "sensor_reading",
            "lod_0": "Motion 25.3, Bucket present, 200 lux",
            "lod_1": {
                "motion": 25.3,
                "motion_baseline": 4.0,
                "person_count": 1,
                "brightness": 200,
            },
            "lod_2": {
                "motion": 25.3,
                "detections": [{"class": "person", "confidence": 0.95}],
            },
        })
        assert r.status_code == 200
        sensor_id = r.json()["id"]

        # Watcher should have auto-published an assessment
        r = await client.get("/bus/log?source=watcher&type=assessment&lod=1")
        assessments = r.json()
        assert len(assessments) >= 1

        assessment = assessments[-1]
        assert assessment["source"] == "watcher"
        assert assessment["type"] == "assessment"
        assert assessment["priority"] == "notable"

        # Assessment LOD 1 should contain trigger details
        data = assessment["data"]
        assert data["trigger"] == "motion_threshold"
        assert data["motion"] == 25.3
        assert data["trigger_wake"] is True

        # Assessment should be linked to the sensor event via parent_id
        assert assessment["parent_id"] == sensor_id

        # LOD 2 should contain full sensor context
        r = await client.get(f"/bus/event/{assessment['id']}?lod=2")
        lod2 = r.json()["data"]
        assert lod2["sensor_event_id"] == sensor_id
        assert lod2["sensor_lod1"]["motion"] == 25.3

        # Gap summary should include the assessment as a notable event
        r = await client.get("/bus/summary")
        summary = r.json()
        assert summary["by_source"].get("watcher", 0) >= 1
        notable_ids = [e["id"] for e in summary["notable_events"]]
        assert assessment["id"] in notable_ids

        # Current sensor state should reflect the reading
        r = await client.get("/bus/current?lod=1")
        current = r.json()
        assert current["data"]["motion"] == 25.3


# ---------------------------------------------------------------------------
# E2E-02: Full conversation → memory curator pipeline
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_conversation_triggers_memory_curator(settings):
    """Publishing a human message then an agent response should trigger the
    memory curator, which calls the LLM gateway (dry run) and publishes a
    memory_decision event linked to the response."""
    async with make_client(settings) as client:
        # Publish human message
        r = await client.post("/bus/event", json={
            "source": "human",
            "type": "message",
            "lod_0": "What do you think about building a home AI?",
            "lod_1": {"text": "What do you think about building a home AI?", "channel": "telegram"},
        })
        msg_id = r.json()["id"]

        # Publish agent response (linked to human message)
        r = await client.post("/bus/event", json={
            "source": "prime_agent",
            "type": "response",
            "parent_id": msg_id,
            "lod_0": "I think it's a fascinating project...",
            "lod_1": {"text": "I think it's a fascinating project with unique challenges around privacy and autonomy."},
        })
        response_id = r.json()["id"]

        # Memory curator should have evaluated and published a decision
        r = await client.get("/bus/log?source=memory_curator&type=memory_decision&lod=1")
        decisions = r.json()
        assert len(decisions) >= 1

        decision = decisions[-1]
        assert decision["parent_id"] == response_id
        decision_data = decision["data"]
        assert "should_store" in decision_data
        assert "importance" in decision_data
        assert "effective_threshold" in decision_data
        assert "memories_today" in decision_data

        # LOD 2 should contain the full curator input/output
        r = await client.get(f"/bus/event/{decision['id']}?lod=2")
        lod2 = r.json()["data"]
        assert "input_human" in lod2
        assert "input_response" in lod2
        assert "curator_response" in lod2

        # LLM gateway should have logged the call (dry run)
        r = await client.get("/bus/log?source=llm_gateway&type=llm_call&lod=1")
        llm_events = r.json()
        curator_calls = [e for e in llm_events if e["data"].get("purpose") == "memory_curator"]
        assert len(curator_calls) >= 1

        # Cost endpoint should reflect the call
        r = await client.get("/llm/costs?period=day")
        costs = r.json()
        assert costs["total_calls"] >= 1


# ---------------------------------------------------------------------------
# E2E-03: Chat history with conversation threading
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_chat_history_preserves_threading(settings):
    """Multiple conversation pairs should appear in order with proper
    parent_id threading in the chat endpoint."""
    async with make_client(settings) as client:
        pairs = [
            ("Good morning!", "Good morning! The room is warm and well-lit."),
            ("How's the GPU?", "GPU is at 65C, running stable."),
            ("Schedule a check for tonight", "Done — scheduled for 10 PM."),
        ]
        msg_ids = []
        resp_ids = []

        for human_text, agent_text in pairs:
            r = await client.post("/bus/event", json={
                "source": "human",
                "type": "message",
                "lod_0": human_text,
                "lod_1": {"text": human_text, "channel": "chat"},
            })
            mid = r.json()["id"]
            msg_ids.append(mid)

            r = await client.post("/bus/event", json={
                "source": "prime_agent",
                "type": "response",
                "parent_id": mid,
                "lod_0": agent_text,
                "lod_1": {"text": agent_text},
            })
            resp_ids.append(r.json()["id"])

        # Fetch chat history
        r = await client.get("/bus/chat?last=10")
        chat = r.json()
        assert len(chat) == 3

        # Verify ordering and threading
        for i, pair in enumerate(chat):
            assert pair["human_event"]["id"] == msg_ids[i]
            assert pair["response_event"]["id"] == resp_ids[i]
            assert pair["response_event"]["parent_id"] == msg_ids[i]
            assert pair["human_event"]["data"]["text"] == pairs[i][0]
            assert pair["response_event"]["data"]["text"] == pairs[i][1]


# ---------------------------------------------------------------------------
# E2E-04: Causal chain from sensor through watcher to agent response
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_full_causal_chain(settings):
    """Trace the full causal chain: sensor → watcher assessment → agent response.
    Each event should be linked via parent_id, and the chain endpoint should
    return them in root-to-leaf order."""
    async with make_client(settings) as client:
        # 1. Sensor event with high motion
        r = await client.post("/bus/event", json={
            "source": "sensor",
            "type": "sensor_reading",
            "lod_0": "Motion 30.0",
            "lod_1": {"motion": 30.0, "motion_baseline": 3.0, "person_count": 1},
        })
        sensor_id = r.json()["id"]

        # 2. Watcher auto-fires assessment (linked to sensor)
        r = await client.get("/bus/log?source=watcher&type=assessment")
        assessments = r.json()
        assessment = [a for a in assessments if a["parent_id"] == sensor_id]
        assert len(assessment) == 1
        assessment_id = assessment[0]["id"]

        # 3. Simulate n8n publishing agent response (linked to assessment)
        r = await client.post("/bus/event", json={
            "source": "prime_agent",
            "type": "response",
            "parent_id": assessment_id,
            "lod_0": "I see significant motion — checking if everything is ok.",
            "lod_1": {"text": "I see significant motion — checking if everything is ok."},
        })
        response_id = r.json()["id"]

        # 4. Trace the chain from the response back to root
        r = await client.get(f"/bus/chain/{response_id}")
        chain = r.json()

        # Should have 3 events: sensor → assessment → response
        assert len(chain) >= 3
        assert chain[0]["id"] == sensor_id
        assert chain[0]["source"] == "sensor"
        assert chain[1]["id"] == assessment_id
        assert chain[1]["source"] == "watcher"
        assert chain[2]["id"] == response_id
        assert chain[2]["source"] == "prime_agent"


# ---------------------------------------------------------------------------
# E2E-05: Watcher config mutation affects trigger behavior
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_watcher_config_mutation_affects_behavior(settings):
    """Changing watcher threshold via API should affect subsequent trigger
    evaluation."""
    async with make_client(settings) as client:
        # Default threshold is 15. Motion of 12 should NOT trigger.
        await client.post("/bus/event", json={
            "source": "sensor",
            "type": "sensor_reading",
            "lod_0": "Motion 12",
            "lod_1": {"motion": 12.0},
        })

        r = await client.get("/bus/log?source=watcher&type=assessment")
        assert len(r.json()) == 0

        # Lower the threshold to 10
        r = await client.put("/watcher/config", json={
            "triggers": {"motion_threshold": {"threshold": 10.0}}
        })
        assert r.status_code == 200

        # Verify config changed
        r = await client.get("/watcher/config")
        assert r.json()["triggers"]["motion_threshold"]["threshold"] == 10.0

        # Now motion of 12 SHOULD trigger
        await client.post("/bus/event", json={
            "source": "sensor",
            "type": "sensor_reading",
            "lod_0": "Motion 12",
            "lod_1": {"motion": 12.0},
        })

        r = await client.get("/bus/log?source=watcher&type=assessment")
        assert len(r.json()) >= 1


# ---------------------------------------------------------------------------
# E2E-06: Circuit breaker full lifecycle through the gateway
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_circuit_breaker_lifecycle(settings):
    """Exercise the circuit breaker through CLOSED → OPEN → HALF_OPEN → CLOSED
    by triggering failures via the actual gateway (with no API key)."""
    settings_no_key = Settings(
        db_path=settings.db_path,
        anthropic_api_key="",  # no key → gateway rejects calls
        llm_dry_run=False,     # not dry run → actually tries API
        heartbeat_enabled=False,
        cb_failure_threshold=3,
        cb_recovery_timeout_seconds=1,  # fast recovery for testing
    )
    async with make_client(settings_no_key) as client:
        # Circuit should start CLOSED
        r = await client.get("/llm/circuit-breaker")
        assert r.json()["state"] == "CLOSED"

        # Trigger memory curator evaluations — each will fail (no API key)
        for i in range(4):
            r_msg = await client.post("/bus/event", json={
                "source": "human",
                "type": "message",
                "lod_0": f"Test message {i}",
                "lod_1": {"text": f"Test message {i}"},
            })
            await client.post("/bus/event", json={
                "source": "prime_agent",
                "type": "response",
                "parent_id": r_msg.json()["id"],
                "lod_0": f"Test response {i}",
                "lod_1": {"text": f"Test response {i}"},
            })

        # After 3+ failures, circuit should be OPEN
        r = await client.get("/llm/circuit-breaker")
        state = r.json()["state"]
        assert state in ("OPEN", "HALF_OPEN")  # might transition quickly with 1s timeout

        # Wait for recovery timeout
        await asyncio.sleep(1.5)

        # Should be HALF_OPEN now
        r = await client.get("/llm/circuit-breaker")
        state = r.json()["state"]
        assert state == "HALF_OPEN"

        # Switch to dry_run so next call succeeds
        await client.put("/llm/config", json={
            "model": "test",
            "dry_run": True,
            "rate_limit_per_minute": 60,
            "queue_max_depth": 20,
            "timeout_seconds": 30,
        })

        # Trigger one more evaluation — should succeed and close the breaker
        r_msg = await client.post("/bus/event", json={
            "source": "human",
            "type": "message",
            "lod_0": "Recovery test",
            "lod_1": {"text": "Recovery test"},
        })
        await client.post("/bus/event", json={
            "source": "prime_agent",
            "type": "response",
            "parent_id": r_msg.json()["id"],
            "lod_0": "Recovery response",
            "lod_1": {"text": "Recovery response"},
        })

        r = await client.get("/llm/circuit-breaker")
        assert r.json()["state"] == "CLOSED"


# ---------------------------------------------------------------------------
# E2E-07: Scheduler task firing
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_scheduler_fires_due_task(settings):
    """Create a task that's already due, manually trigger the scheduler's
    check loop, and verify the scheduled_wake event appears."""
    app = create_app(settings)

    async with lifespan(app):
        from httpx import ASGITransport, AsyncClient

        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            # Create a task that's already past due
            from datetime import datetime, timezone
            past = datetime(2020, 1, 1, tzinfo=timezone.utc).isoformat()

            r = await client.post("/scheduler/task", json={
                "wake_at": past,
                "reason": "Overdue morning briefing",
                "context": {"trigger": "e2e_test"},
                "priority": "routine",
            })
            assert r.status_code == 200
            task_id = r.json()["task_id"]

            # Manually trigger the scheduler's task check
            scheduler = app.state.scheduler
            task_store = app.state.task_store

            due = await task_store.get_due_tasks()
            assert any(t.task_id == task_id for t in due)

            for task in due:
                if task.task_id == task_id:
                    await scheduler._fire_task(task)

            # Task should now be fired
            r = await client.get(f"/scheduler/task/{task_id}")
            assert r.json()["status"] == "fired"

            # A scheduled_wake event should exist in the log
            r = await client.get("/bus/log?source=scheduler&type=scheduled_wake&lod=1")
            wakes = r.json()
            matching = [w for w in wakes if w["data"].get("task_id") == task_id]
            assert len(matching) == 1
            assert matching[0]["data"]["reason"] == "Overdue morning briefing"


# ---------------------------------------------------------------------------
# E2E-08: Heartbeat fires and produces pulse events
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_heartbeat_fires_pulse(settings):
    """Manually trigger the heartbeat and verify a pulse event is published
    with the expected LOD 0/1 structure."""
    app = create_app(settings)

    async with lifespan(app):
        from httpx import ASGITransport, AsyncClient

        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            # Publish a sensor reading so heartbeat has something to summarize
            await client.post("/bus/event", json={
                "source": "sensor",
                "type": "sensor_reading",
                "lod_0": "Motion 3.0, room empty",
                "lod_1": {"motion": 3.0, "person_count": 0, "brightness": 50},
            })

            # Manually fire heartbeat
            scheduler = app.state.scheduler
            await scheduler._fire_heartbeat()

            # Should see a pulse event
            r = await client.get("/bus/log?source=heartbeat&type=pulse&lod=1")
            pulses = [p for p in r.json() if p["data"].get("pulse_number")]
            assert len(pulses) >= 1

            pulse = pulses[-1]
            assert pulse["data"]["pulse_number"] >= 1
            assert "sensor_summary" in pulse["data"]

            # Check LOD 0 has the expected format
            r = await client.get(f"/bus/event/{pulse['id']}?lod=0")
            lod0 = r.json()["data"]
            assert isinstance(lod0, str)
            assert "Pulse #" in lod0


# ---------------------------------------------------------------------------
# E2E-09: LLM budget enforcement through the full pipeline
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_llm_budget_enforcement(settings):
    """Set a very low token budget, trigger memory curator, and verify
    the budget exceeded error is logged."""
    async with make_client(settings) as client:
        # Set extremely low per-call budget
        r = await client.put("/llm/budget", json={
            "max_tokens_per_call": 1,  # impossibly low
            "max_tokens_per_hour": 50000,
            "max_tokens_per_day": 500000,
            "max_cost_per_day": 5.0,
        })
        assert r.status_code == 200

        # Trigger memory curator (needs max_tokens=300 but budget is 1)
        r_msg = await client.post("/bus/event", json={
            "source": "human",
            "type": "message",
            "lod_0": "Budget test message",
            "lod_1": {"text": "Budget test message"},
        })
        await client.post("/bus/event", json={
            "source": "prime_agent",
            "type": "response",
            "parent_id": r_msg.json()["id"],
            "lod_0": "Budget test response",
            "lod_1": {"text": "Budget test response"},
        })

        # The curator call should have been rejected due to budget
        # Check that a budget-related LLM event was published
        r = await client.get("/bus/log?source=llm_gateway&lod=1")
        llm_events = r.json()
        budget_events = [
            e for e in llm_events
            if isinstance(e.get("data"), dict)
            and "exceeds" in str(e["data"].get("error", "")).lower()
        ]
        assert len(budget_events) >= 1


# ---------------------------------------------------------------------------
# E2E-10: Multiple watcher triggers from different sensor anomalies
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_multiple_watcher_triggers(settings):
    """A sensor event with both high motion AND high GPU temp should trigger
    both the motion and system_anomaly triggers."""
    async with make_client(settings) as client:
        await client.post("/bus/event", json={
            "source": "sensor",
            "type": "sensor_reading",
            "lod_0": "Motion 20, GPU 85C",
            "lod_1": {
                "motion": 20.0,
                "motion_baseline": 3.0,
                "gpu_temp": 85.0,
                "person_count": 1,
            },
        })

        r = await client.get("/bus/log?source=watcher&type=assessment&lod=1")
        assessments = r.json()

        triggers_seen = set()
        for a in assessments:
            if isinstance(a["data"], dict):
                triggers_seen.add(a["data"].get("trigger"))

        assert "motion_threshold" in triggers_seen
        assert "system_anomaly" in triggers_seen


# ---------------------------------------------------------------------------
# E2E-11: Temporal context window
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_temporal_context_window(settings):
    """Events published around the same time should appear in each other's
    temporal context window."""
    async with make_client(settings) as client:
        # Publish several events in quick succession
        ids = []
        for i in range(3):
            r = await client.post("/bus/event", json={
                "source": "sensor",
                "type": "sensor_reading",
                "lod_0": f"Reading {i}",
                "lod_1": {"value": i},
            })
            ids.append(r.json()["id"])

        # Query context around the middle event
        r = await client.get(f"/bus/context/{ids[1]}?window=300")
        context = r.json()

        # All 3 events should be in the context (plus startup event)
        context_ids = {e["id"] for e in context}
        for eid in ids:
            assert eid in context_ids


# ---------------------------------------------------------------------------
# E2E-12: Data survives restart (full flow, not just chat)
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_full_state_survives_restart(settings):
    """Events, scheduled tasks, and config all persist across app restarts."""
    # Session 1: create data
    async with make_client(settings) as c1:
        # Create events
        await c1.post("/bus/event", json={
            "source": "sensor",
            "type": "sensor_reading",
            "lod_0": "Persistent sensor data",
            "lod_1": {"motion": 5.0},
        })

        # Create scheduled task
        r = await c1.post("/scheduler/task", json={
            "wake_in_minutes": 60,
            "reason": "Persistent task",
        })
        task_id = r.json()["task_id"]

        # Set config
        await c1.put("/config/memory", json={
            "base_importance_threshold": 7.0,
            "decay_factor": 0.8,
            "max_per_exchange": 1,
            "urgent_override_threshold": 9.5,
            "enabled": True,
        })

        # Get event count
        r = await c1.get("/health")
        count_before = r.json()["event_count"]

    # Session 2: verify everything persisted
    async with make_client(settings) as c2:
        # Events survived
        r = await c2.get("/health")
        # New session adds a startup event, so count should be >= count_before
        assert r.json()["event_count"] >= count_before

        # Sensor data is still there
        r = await c2.get("/bus/log?source=sensor")
        sensor_events = [e for e in r.json() if e["data"] == "Persistent sensor data"]
        assert len(sensor_events) >= 1

        # Scheduled task survived
        r = await c2.get(f"/scheduler/task/{task_id}")
        assert r.status_code == 200
        assert r.json()["reason"] == "Persistent task"
        assert r.json()["status"] == "pending"

        # Config survived
        r = await c2.get("/config/memory")
        assert r.json()["base_importance_threshold"] == 7.0
        assert r.json()["decay_factor"] == 0.8
