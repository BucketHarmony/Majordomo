"""Acceptance tests T-01 through T-09 from REQUIREMENTS.md."""

from __future__ import annotations

import pytest

from majordomo_bus.config import Settings
from tests.helpers import make_client


@pytest.fixture
def settings(tmp_path):
    return Settings(
        db_path=str(tmp_path / "test.db"),
        anthropic_api_key="test-key",
        llm_dry_run=True,
        heartbeat_enabled=False,
    )


async def _create_conversation(client, human_text: str, agent_text: str) -> tuple:
    r = await client.post("/bus/event", json={
        "source": "human",
        "type": "message",
        "lod_0": human_text[:100],
        "lod_1": {"text": human_text, "channel": "telegram"},
    })
    msg_id = r.json()["id"]

    r = await client.post("/bus/event", json={
        "source": "prime_agent",
        "type": "response",
        "parent_id": msg_id,
        "lod_0": agent_text[:100],
        "lod_1": {"text": agent_text},
    })
    resp_id = r.json()["id"]
    return msg_id, resp_id


@pytest.mark.asyncio
async def test_t01_rolling_chat_survives_restart(settings):
    """T-01: Rolling chat history persists across app restarts."""
    # Session 1
    async with make_client(settings) as c1:
        await _create_conversation(c1, "Hello there", "Hi! How can I help?")
        await _create_conversation(c1, "What's the weather?", "It's sunny today.")
        await _create_conversation(c1, "Thanks!", "You're welcome!")

        resp = await c1.get("/bus/chat?last=10")
        assert len(resp.json()) == 3

    # Session 2 (same DB path)
    async with make_client(settings) as c2:
        resp = await c2.get("/bus/chat?last=10")
        pairs = resp.json()
        assert len(pairs) == 3
        assert pairs[0]["human_event"]["data"]["text"] == "Hello there"
        assert pairs[2]["human_event"]["data"]["text"] == "Thanks!"


@pytest.mark.asyncio
async def test_t02_agent_wake_history(settings):
    """T-02: Agent can see its own wake history."""
    async with make_client(settings) as client:
        await _create_conversation(client, "First message", "First response")
        await _create_conversation(client, "Second message", "Second response")

        resp = await client.get("/bus/log?type=response&source=prime_agent&lod=0")
        data = resp.json()
        responses = [e for e in data if e["type"] == "response"]
        assert len(responses) >= 2


@pytest.mark.asyncio
async def test_t03_watcher_fires_and_visible(settings):
    """T-03: Watcher fires on high motion and assessment is visible."""
    async with make_client(settings) as client:
        await client.post("/bus/event", json={
            "source": "sensor",
            "type": "sensor_reading",
            "lod_0": "Motion 22.6",
            "lod_1": {"motion": 22.6, "motion_baseline": 3.0},
        })

        resp = await client.get("/bus/log?source=watcher&lod=0")
        data = resp.json()
        assessments = [e for e in data if e["type"] == "assessment"]
        assert len(assessments) >= 1
        assert "Motion spike" in assessments[0]["data"]


@pytest.mark.asyncio
async def test_t04_causal_chain(settings):
    """T-04: Causal chain traces sensor -> watcher -> agent response."""
    async with make_client(settings) as client:
        r = await client.post("/bus/event", json={
            "source": "sensor",
            "type": "sensor_reading",
            "lod_0": "Motion 18.2",
            "lod_1": {"motion": 18.2, "motion_baseline": 5.0},
        })
        sensor_id = r.json()["id"]

        resp = await client.get("/bus/log?source=watcher&type=assessment")
        assessments = resp.json()
        assert len(assessments) >= 1
        assessment_id = assessments[-1]["id"]

        r = await client.post("/bus/event", json={
            "source": "prime_agent",
            "type": "response",
            "parent_id": assessment_id,
            "lod_0": "I noticed motion, checking...",
            "lod_1": {"text": "I noticed motion, checking..."},
        })
        response_id = r.json()["id"]

        resp = await client.get(f"/bus/chain/{response_id}")
        chain = resp.json()
        assert len(chain) >= 2
        sources = [e["source"] for e in chain]
        assert "watcher" in sources


@pytest.mark.asyncio
async def test_t05_gap_summary(settings):
    """T-05: Gap summary covers events."""
    async with make_client(settings) as client:
        await client.post("/bus/event", json={
            "source": "sensor",
            "type": "sensor_reading",
            "lod_0": "Motion 3.0",
            "lod_1": {"motion": 3.0},
        })
        await client.post("/bus/event", json={
            "source": "watcher",
            "type": "assessment",
            "priority": "notable",
            "lod_0": "Something notable",
        })

        resp = await client.get("/bus/summary")
        data = resp.json()
        assert data["total_events"] >= 2
        assert "sensor" in data["by_source"]
        assert len(data["notable_events"]) >= 1


@pytest.mark.asyncio
async def test_t06_lod_drilling(settings):
    """T-06: LOD drilling — same event at LOD 0, 1, 2."""
    async with make_client(settings) as client:
        r = await client.post("/bus/event", json={
            "source": "watcher",
            "type": "assessment",
            "lod_0": "Motion spike 18.2",
            "lod_1": {"trigger": "motion_threshold", "motion": 18.2, "threshold": 15.0},
            "lod_2": {"trigger": "motion_threshold", "motion": 18.2, "full_sensor": {"brightness": 100}},
        })
        event_id = r.json()["id"]

        resp = await client.get(f"/bus/event/{event_id}?lod=0")
        assert resp.json()["data"] == "Motion spike 18.2"

        resp = await client.get(f"/bus/event/{event_id}?lod=1")
        assert resp.json()["data"]["trigger"] == "motion_threshold"

        resp = await client.get(f"/bus/event/{event_id}?lod=2")
        assert "full_sensor" in resp.json()["data"]


@pytest.mark.asyncio
async def test_t07_llm_cost_tracking(settings):
    """T-07: LLM Gateway cost tracking."""
    async with make_client(settings) as client:
        await _create_conversation(client, "Tell me about the weather", "It's sunny")

        resp = await client.get("/llm/costs?period=day")
        data = resp.json()
        assert "total_calls" in data


@pytest.mark.asyncio
async def test_t08_circuit_breaker(settings):
    """T-08: Circuit breaker state is visible."""
    async with make_client(settings) as client:
        resp = await client.get("/llm/circuit-breaker")
        data = resp.json()
        assert data["state"] == "CLOSED"


@pytest.mark.asyncio
async def test_t09_scheduler(settings):
    """T-09: Scheduler task creation and listing."""
    async with make_client(settings) as client:
        resp = await client.post("/scheduler/task", json={
            "wake_in_minutes": 2,
            "reason": "Test heartbeat",
        })
        assert resp.status_code == 200
        task_id = resp.json()["task_id"]

        resp = await client.get("/scheduler/tasks")
        tasks = resp.json()
        assert any(t["task_id"] == task_id for t in tasks)
