"""Tests for AgentRegistry."""

from __future__ import annotations

import pytest


@pytest.mark.asyncio
async def test_list_agents_empty(db):
    """Fresh DB has seeded 'domo' agent from migration; delete it to test empty."""
    from majordomo_bus.db.agent_registry import AgentRegistry

    registry = AgentRegistry(db)
    # Remove the seeded domo agent to test truly empty behavior
    await db.execute("DELETE FROM agents")
    await db.commit()

    agents = await registry.list_agents()
    assert agents == []


@pytest.mark.asyncio
async def test_register_and_get(agent_registry):
    """Register an agent and retrieve it by agent_id."""
    result = await agent_registry.register("test-agent", {
        "display_name": "[TEST] Test Agent",
        "agent_type": "local",
        "model": "llama-3",
        "wake_url": "http://localhost:9000/wake",
        "wake_on": ["watcher_alert"],
        "memory_enabled": True,
        "enabled": True,
        "config": {"temperature": 0.7},
    })
    assert result is not None
    assert result["agent_id"] == "test-agent"
    assert result["display_name"] == "[TEST] Test Agent"
    assert result["agent_type"] == "local"
    assert result["model"] == "llama-3"
    assert result["wake_on"] == ["watcher_alert"]
    assert result["config"] == {"temperature": 0.7}

    fetched = await agent_registry.get_agent("test-agent")
    assert fetched is not None
    assert fetched["agent_id"] == "test-agent"
    assert fetched["display_name"] == "[TEST] Test Agent"


@pytest.mark.asyncio
async def test_register_defaults(agent_registry):
    """Register with minimal data, verify defaults are applied."""
    result = await agent_registry.register("minimal-agent", {})
    assert result is not None
    assert result["agent_id"] == "minimal-agent"
    assert result["display_name"] == "minimal-agent"  # defaults to agent_id
    assert result["agent_type"] == "remote"  # default
    assert result["model"] == ""
    assert result["wake_url"] == ""
    assert result["wake_on"] == []
    assert result["memory_enabled"] is True  # default
    assert result["enabled"] is True  # default
    assert result["config"] == {}


@pytest.mark.asyncio
async def test_update_agent(agent_registry):
    """Register an agent, then update specific fields."""
    await agent_registry.register("updatable", {
        "display_name": "[TEST] Original Name",
        "model": "gpt-4",
    })

    updated = await agent_registry.update("updatable", {
        "display_name": "[TEST] Updated Name",
    })
    assert updated is not None
    assert updated["display_name"] == "[TEST] Updated Name"
    assert updated["model"] == "gpt-4"  # unchanged field preserved


@pytest.mark.asyncio
async def test_update_nonexistent(agent_registry):
    """Updating a non-existent agent returns None."""
    result = await agent_registry.update("ghost", {"display_name": "[TEST] Ghost"})
    assert result is None


@pytest.mark.asyncio
async def test_delete_agent(agent_registry):
    """Register, delete, verify gone."""
    await agent_registry.register("doomed", {
        "display_name": "[TEST] Doomed Agent",
    })
    fetched = await agent_registry.get_agent("doomed")
    assert fetched is not None

    deleted = await agent_registry.delete("doomed")
    assert deleted is True

    fetched = await agent_registry.get_agent("doomed")
    assert fetched is None


@pytest.mark.asyncio
async def test_delete_nonexistent(agent_registry):
    """Deleting a non-existent agent returns False."""
    deleted = await agent_registry.delete("does-not-exist")
    assert deleted is False


@pytest.mark.asyncio
async def test_list_enabled_only(agent_registry):
    """Register enabled and disabled agents, filter by enabled_only."""
    await agent_registry.register("enabled-agent", {
        "display_name": "[TEST] Enabled Agent",
        "enabled": True,
    })
    await agent_registry.register("disabled-agent", {
        "display_name": "[TEST] Disabled Agent",
        "enabled": False,
    })

    all_agents = await agent_registry.list_agents(enabled_only=False)
    all_ids = {a["agent_id"] for a in all_agents}
    assert "enabled-agent" in all_ids
    assert "disabled-agent" in all_ids

    enabled_agents = await agent_registry.list_agents(enabled_only=True)
    enabled_ids = {a["agent_id"] for a in enabled_agents}
    assert "enabled-agent" in enabled_ids
    assert "disabled-agent" not in enabled_ids


@pytest.mark.asyncio
async def test_register_upsert(agent_registry):
    """Registering the same agent_id twice overwrites the first."""
    await agent_registry.register("upsert-test", {
        "display_name": "[TEST] Version 1",
        "model": "haiku",
    })
    first = await agent_registry.get_agent("upsert-test")
    assert first["display_name"] == "[TEST] Version 1"
    assert first["model"] == "haiku"

    await agent_registry.register("upsert-test", {
        "display_name": "[TEST] Version 2",
        "model": "sonnet",
    })
    second = await agent_registry.get_agent("upsert-test")
    assert second["display_name"] == "[TEST] Version 2"
    assert second["model"] == "sonnet"
