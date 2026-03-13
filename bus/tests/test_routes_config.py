"""Tests for config, scheduler, and LLM routes."""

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


@pytest.mark.asyncio
async def test_scheduler_task_lifecycle(settings):
    async with make_client(settings) as client:
        resp = await client.post("/scheduler/task", json={
            "wake_in_minutes": 60,
            "reason": "Test task",
        })
        assert resp.status_code == 200
        task_id = resp.json()["task_id"]

        resp = await client.get("/scheduler/tasks")
        assert resp.status_code == 200
        assert any(t["task_id"] == task_id for t in resp.json())

        resp = await client.delete(f"/scheduler/task/{task_id}")
        assert resp.status_code == 200
        assert resp.json()["status"] == "cancelled"


@pytest.mark.asyncio
async def test_heartbeat_config(settings):
    async with make_client(settings) as client:
        resp = await client.get("/scheduler/heartbeat")
        assert resp.status_code == 200

        resp = await client.put("/scheduler/heartbeat", json={
            "interval_minutes": 5,
            "enabled": True,
        })
        assert resp.status_code == 200
        assert resp.json()["interval_minutes"] == 5


@pytest.mark.asyncio
async def test_llm_costs(settings):
    async with make_client(settings) as client:
        resp = await client.get("/llm/costs?period=day")
        assert resp.status_code == 200
        assert "total_calls" in resp.json()


@pytest.mark.asyncio
async def test_llm_budget(settings):
    async with make_client(settings) as client:
        resp = await client.get("/llm/budget")
        assert resp.status_code == 200

        resp = await client.put("/llm/budget", json={
            "max_tokens_per_call": 1000,
            "max_tokens_per_hour": 100000,
            "max_tokens_per_day": 1000000,
            "max_cost_per_day": 10.0,
        })
        assert resp.status_code == 200
        assert resp.json()["max_tokens_per_call"] == 1000


@pytest.mark.asyncio
async def test_llm_config(settings):
    async with make_client(settings) as client:
        resp = await client.get("/llm/config")
        assert resp.status_code == 200
        assert resp.json()["dry_run"] is True

        resp = await client.put("/llm/config", json={
            "model": "claude-haiku-4-5-20251001",
            "dry_run": False,
            "rate_limit_per_minute": 10,
            "queue_max_depth": 30,
            "timeout_seconds": 60,
        })
        assert resp.status_code == 200


@pytest.mark.asyncio
async def test_circuit_breaker(settings):
    async with make_client(settings) as client:
        resp = await client.get("/llm/circuit-breaker")
        assert resp.status_code == 200
        assert resp.json()["state"] == "CLOSED"


@pytest.mark.asyncio
async def test_memory_config(settings):
    async with make_client(settings) as client:
        resp = await client.get("/config/memory")
        assert resp.status_code == 200

        resp = await client.put("/config/memory", json={
            "base_importance_threshold": 4.0,
            "decay_factor": 0.3,
            "max_per_exchange": 3,
            "urgent_override_threshold": 8.0,
            "enabled": True,
        })
        assert resp.status_code == 200
        assert resp.json()["base_importance_threshold"] == 4.0


@pytest.mark.asyncio
async def test_webhook_config(settings):
    async with make_client(settings) as client:
        resp = await client.get("/config/webhooks")
        assert resp.status_code == 200

        resp = await client.put("/config/webhooks", json={
            "agent_wake_url": "http://localhost:5678/webhook/wake",
            "haiku_assessment_url": "",
        })
        assert resp.status_code == 200


@pytest.mark.asyncio
async def test_watcher_config(settings):
    async with make_client(settings) as client:
        resp = await client.get("/watcher/config")
        assert resp.status_code == 200
        data = resp.json()
        assert data["enabled"] is True
        assert "motion_threshold" in data["triggers"]


@pytest.mark.asyncio
async def test_subscribers_config(settings):
    async with make_client(settings) as client:
        resp = await client.get("/config/subscribers")
        assert resp.status_code == 200


# --- Agent CRUD routes ---


@pytest.mark.asyncio
async def test_agents_list_with_seeded_domo(settings):
    """GET /config/agents returns at least the seeded 'domo' agent."""
    async with make_client(settings) as client:
        resp = await client.get("/config/agents")
        assert resp.status_code == 200
        agents = resp.json()
        agent_ids = [a["agent_id"] for a in agents]
        assert "domo" in agent_ids


@pytest.mark.asyncio
async def test_agents_koda_seeded(settings):
    """Koda is seeded alongside domo in the agent registry."""
    async with make_client(settings) as client:
        resp = await client.get("/config/agents")
        assert resp.status_code == 200
        agents = resp.json()
        agent_ids = [a["agent_id"] for a in agents]
        assert "koda" in agent_ids
        koda = next(a for a in agents if a["agent_id"] == "koda")
        assert koda["display_name"] == "Koda"
        assert koda["agent_type"] == "local"
        assert koda["model"] == "qwen3.5:35b-a3b"
        assert koda["enabled"] is True


@pytest.mark.asyncio
async def test_agents_register_and_get(settings):
    """PUT to register, then GET to retrieve."""
    async with make_client(settings) as client:
        resp = await client.put("/config/agents/test-agent", json={
            "display_name": "[TEST] Test Agent",
            "agent_type": "local",
            "model": "llama-3",
            "wake_on": ["watcher_alert"],
            "memory_enabled": True,
            "enabled": True,
        })
        assert resp.status_code == 200
        data = resp.json()
        assert data["agent_id"] == "test-agent"
        assert data["display_name"] == "[TEST] Test Agent"

        resp = await client.get("/config/agents/test-agent")
        assert resp.status_code == 200
        data = resp.json()
        assert data["agent_id"] == "test-agent"
        assert data["display_name"] == "[TEST] Test Agent"
        assert data["agent_type"] == "local"


@pytest.mark.asyncio
async def test_agents_delete(settings):
    """PUT to register, DELETE to remove, verify gone."""
    async with make_client(settings) as client:
        resp = await client.put("/config/agents/delete-me", json={
            "display_name": "[TEST] Delete Me",
        })
        assert resp.status_code == 200

        resp = await client.delete("/config/agents/delete-me")
        assert resp.status_code == 200
        assert resp.json()["status"] == "deleted"

        resp = await client.get("/config/agents/delete-me")
        assert resp.status_code == 404


@pytest.mark.asyncio
async def test_agents_get_not_found(settings):
    """GET a nonexistent agent returns 404."""
    async with make_client(settings) as client:
        resp = await client.get("/config/agents/nonexistent")
        assert resp.status_code == 404


@pytest.mark.asyncio
async def test_vice_seeded_with_observer(settings):
    """Vice is seeded with 'observer' in wake_on."""
    async with make_client(settings) as client:
        resp = await client.get("/config/agents/vice")
        assert resp.status_code == 200
        vice = resp.json()
        assert "observer" in vice["wake_on"]
        assert "agent_message" in vice["wake_on"]
