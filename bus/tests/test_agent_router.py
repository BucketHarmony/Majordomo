"""Tests for AgentRouter — agent-to-agent message routing with guard rails."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, patch

import pytest
import pytest_asyncio

from majordomo_bus.agent_router import AgentRouter
from majordomo_bus.db.agent_registry import AgentRegistry
from majordomo_bus.db.config_store import ConfigStore
from majordomo_bus.models.event import EventCreate, EventSource, EventType, Priority
from majordomo_bus.notifications.webhook import WebhookNotifier
from majordomo_bus.store.event_store import EventStore


@pytest_asyncio.fixture
async def webhook():
    wh = WebhookNotifier()
    wh.fire_agent_message = AsyncMock(return_value=True)
    return wh


@pytest_asyncio.fixture
async def router(event_store, webhook, agent_registry, config_store):
    r = AgentRouter(
        event_store=event_store,
        webhook=webhook,
        agent_registry=agent_registry,
        config_store=config_store,
    )
    r.enabled = True
    r.cooldown_seconds = 0  # disable cooldown for most tests
    return r


async def _register_agents(registry: AgentRegistry) -> None:
    """Register test agents domo and koda. Disables seeded Vice to avoid observer side-effects."""
    await registry.register("domo", {
        "display_name": "Domo",
        "agent_type": "remote",
        "model": "claude-sonnet-4-5",
        "wake_url": "http://n8n:5678/webhook/majordomo",
        "wake_on": ["agent_message"],
        "enabled": True,
    })
    await registry.register("koda", {
        "display_name": "Koda",
        "agent_type": "local",
        "model": "mistral-small:24b",
        "wake_url": "http://n8n:5678/webhook/koda",
        "wake_on": ["agent_message"],
        "enabled": True,
    })
    # Disable seeded Vice so observer CC doesn't affect basic routing tests
    await registry.update("vice", {"enabled": False})


async def _register_agents_with_observer(registry: AgentRegistry) -> None:
    """Register domo, koda, and vice (observer)."""
    await _register_agents(registry)
    await registry.register("vice", {
        "display_name": "Vice",
        "agent_type": "local",
        "model": "qwen3.5:35b-a3b",
        "wake_url": "http://n8n:5678/webhook/vice",
        "wake_on": ["agent_message", "observer"],
        "enabled": True,
    })


# --- Basic routing ---


@pytest.mark.asyncio
async def test_routes_agent_message(event_store, webhook, router, agent_registry):
    await _register_agents(agent_registry)

    await event_store.publish(EventCreate(
        source=EventSource.PRIME_AGENT,
        type=EventType.AGENT_MESSAGE,
        agent_id="domo",
        target_agent="koda",
        lod_0="Hey Koda, what do you think?",
    ))

    webhook.fire_agent_message.assert_called_once_with(
        url="http://n8n:5678/webhook/koda",
        event_id=webhook.fire_agent_message.call_args.kwargs["event_id"],
        message="Hey Koda, what do you think?",
        from_agent="domo",
        target_agent="koda",
    )


@pytest.mark.asyncio
async def test_ignores_non_agent_message(event_store, webhook, router, agent_registry):
    await _register_agents(agent_registry)

    await event_store.publish(EventCreate(
        source=EventSource.HUMAN,
        type=EventType.MESSAGE,
        lod_0="Hello world",
    ))

    webhook.fire_agent_message.assert_not_called()


@pytest.mark.asyncio
async def test_ignores_missing_target(event_store, webhook, router, agent_registry):
    await _register_agents(agent_registry)

    await event_store.publish(EventCreate(
        source=EventSource.PRIME_AGENT,
        type=EventType.AGENT_MESSAGE,
        agent_id="domo",
        lod_0="Message with no target",
    ))

    webhook.fire_agent_message.assert_not_called()


# --- Kill switch ---


@pytest.mark.asyncio
async def test_kill_switch(event_store, webhook, router, agent_registry):
    await _register_agents(agent_registry)
    router.enabled = False

    await event_store.publish(EventCreate(
        source=EventSource.PRIME_AGENT,
        type=EventType.AGENT_MESSAGE,
        agent_id="domo",
        target_agent="koda",
        lod_0="Should be ignored",
    ))

    webhook.fire_agent_message.assert_not_called()


# --- Chain depth guard rail ---


@pytest.mark.asyncio
async def test_chain_depth_blocks(event_store, webhook, router, agent_registry):
    await _register_agents(agent_registry)
    router.max_chain_depth = 3

    # Build a chain of agent_message events
    parent_id = None
    for i in range(3):
        evt = await event_store.publish(EventCreate(
            source=EventSource.PRIME_AGENT,
            type=EventType.AGENT_MESSAGE,
            agent_id="domo" if i % 2 == 0 else "koda",
            target_agent="koda" if i % 2 == 0 else "domo",
            parent_id=parent_id,
            lod_0=f"Message {i+1}",
        ))
        parent_id = evt.id

    # The 4th message in the chain should be blocked
    webhook.fire_agent_message.reset_mock()
    await event_store.publish(EventCreate(
        source=EventSource.PRIME_AGENT,
        type=EventType.AGENT_MESSAGE,
        agent_id="domo",
        target_agent="koda",
        parent_id=parent_id,
        lod_0="Message 4 — should be blocked",
    ))

    webhook.fire_agent_message.assert_not_called()

    # Verify a blocking assessment was published
    log = await event_store.get_log(source="watcher", type="assessment")
    assert len(log) >= 1
    assert "chain depth" in log[-1].data.lower()


# --- Cooldown guard rail ---


@pytest.mark.asyncio
async def test_cooldown_blocks(event_store, webhook, router, agent_registry):
    await _register_agents(agent_registry)
    router.cooldown_seconds = 9999  # very long cooldown

    await event_store.publish(EventCreate(
        source=EventSource.PRIME_AGENT,
        type=EventType.AGENT_MESSAGE,
        agent_id="domo",
        target_agent="koda",
        lod_0="First message",
    ))

    assert webhook.fire_agent_message.call_count == 1

    # Second message from same agent should be blocked by cooldown
    await event_store.publish(EventCreate(
        source=EventSource.PRIME_AGENT,
        type=EventType.AGENT_MESSAGE,
        agent_id="domo",
        target_agent="koda",
        lod_0="Second message — too fast",
    ))

    assert webhook.fire_agent_message.call_count == 1  # still just 1

    # Check cooldown assessment was published
    log = await event_store.get_log(source="watcher", type="assessment")
    cooldown_assessments = [e for e in log if "cooldown" in (e.data or "").lower()]
    assert len(cooldown_assessments) >= 1


# --- Allowed pairs guard rail ---


@pytest.mark.asyncio
async def test_allowed_pairs_blocks(event_store, webhook, router, agent_registry):
    await _register_agents(agent_registry)
    router.allowed_pairs = [["domo", "koda"]]  # only domo→koda

    # domo→koda should work
    await event_store.publish(EventCreate(
        source=EventSource.PRIME_AGENT,
        type=EventType.AGENT_MESSAGE,
        agent_id="domo",
        target_agent="koda",
        lod_0="Allowed direction",
    ))
    assert webhook.fire_agent_message.call_count == 1

    # koda→domo should be blocked
    await event_store.publish(EventCreate(
        source=EventSource.PRIME_AGENT,
        type=EventType.AGENT_MESSAGE,
        agent_id="koda",
        target_agent="domo",
        lod_0="Blocked direction",
    ))
    assert webhook.fire_agent_message.call_count == 1  # still 1


@pytest.mark.asyncio
async def test_empty_allowed_pairs_allows_all(event_store, webhook, router, agent_registry):
    await _register_agents(agent_registry)
    router.allowed_pairs = []

    await event_store.publish(EventCreate(
        source=EventSource.PRIME_AGENT,
        type=EventType.AGENT_MESSAGE,
        agent_id="koda",
        target_agent="domo",
        lod_0="Should be allowed",
    ))
    assert webhook.fire_agent_message.call_count == 1


# --- Target agent validation ---


@pytest.mark.asyncio
async def test_target_not_found(event_store, webhook, router, agent_registry):
    await _register_agents(agent_registry)

    await event_store.publish(EventCreate(
        source=EventSource.PRIME_AGENT,
        type=EventType.AGENT_MESSAGE,
        agent_id="domo",
        target_agent="nonexistent",
        lod_0="Should fail",
    ))

    webhook.fire_agent_message.assert_not_called()


@pytest.mark.asyncio
async def test_target_disabled(event_store, webhook, router, agent_registry):
    await _register_agents(agent_registry)
    await agent_registry.update("koda", {"enabled": False})

    await event_store.publish(EventCreate(
        source=EventSource.PRIME_AGENT,
        type=EventType.AGENT_MESSAGE,
        agent_id="domo",
        target_agent="koda",
        lod_0="Should fail — koda disabled",
    ))

    webhook.fire_agent_message.assert_not_called()


@pytest.mark.asyncio
async def test_target_no_wake_url(event_store, webhook, router, agent_registry):
    await _register_agents(agent_registry)
    await agent_registry.update("koda", {"wake_url": ""})

    await event_store.publish(EventCreate(
        source=EventSource.PRIME_AGENT,
        type=EventType.AGENT_MESSAGE,
        agent_id="domo",
        target_agent="koda",
        lod_0="Should fail — no URL",
    ))

    webhook.fire_agent_message.assert_not_called()


# --- Config management ---


@pytest.mark.asyncio
async def test_load_config(event_store, webhook, agent_registry, config_store):
    await config_store.set("agent_chat", {
        "enabled": True,
        "max_chain_depth": 10,
        "cooldown_seconds": 30,
        "allowed_pairs": [["domo", "koda"]],
    })

    router = AgentRouter(
        event_store=event_store,
        webhook=webhook,
        agent_registry=agent_registry,
        config_store=config_store,
    )
    await router.load_config()

    assert router.enabled is True
    assert router.max_chain_depth == 10
    assert router.cooldown_seconds == 30
    assert router.allowed_pairs == [["domo", "koda"]]


@pytest.mark.asyncio
async def test_apply_config(event_store, webhook, agent_registry, config_store):
    router = AgentRouter(
        event_store=event_store,
        webhook=webhook,
        agent_registry=agent_registry,
        config_store=config_store,
    )

    await router.apply_config({
        "enabled": True,
        "max_chain_depth": 4,
        "cooldown_seconds": 20,
        "allowed_pairs": [["a", "b"]],
    })

    assert router.enabled is True
    assert router.max_chain_depth == 4
    assert router.cooldown_seconds == 20
    assert router.allowed_pairs == [["a", "b"]]


@pytest.mark.asyncio
async def test_get_config(event_store, webhook, agent_registry, config_store):
    router = AgentRouter(
        event_store=event_store,
        webhook=webhook,
        agent_registry=agent_registry,
        config_store=config_store,
    )

    conf = router.get_config()
    assert conf == {
        "enabled": False,
        "max_chain_depth": 6,
        "cooldown_seconds": 10,
        "allowed_pairs": [],
    }


# --- target_agent field on events ---


@pytest.mark.asyncio
async def test_target_agent_persisted(event_store):
    """Verify target_agent is stored and retrievable."""
    evt = await event_store.publish(EventCreate(
        source=EventSource.PRIME_AGENT,
        type=EventType.AGENT_MESSAGE,
        agent_id="domo",
        target_agent="koda",
        lod_0="Test message",
    ))

    fetched = await event_store.get_event(evt.id)
    assert fetched is not None
    assert fetched.target_agent == "koda"


# --- Observer CC ---


@pytest.mark.asyncio
async def test_observer_cc_on_agent_message(event_store, webhook, router, agent_registry):
    """Observer agent gets CC'd when agent_message is routed to a different target."""
    await _register_agents_with_observer(agent_registry)

    await event_store.publish(EventCreate(
        source=EventSource.PRIME_AGENT,
        type=EventType.AGENT_MESSAGE,
        agent_id="domo",
        target_agent="koda",
        lod_0="Hey Koda, what do you think?",
    ))

    # Primary fire + observer CC = 2 calls
    assert webhook.fire_agent_message.call_count == 2

    # First call: primary target (koda)
    primary_call = webhook.fire_agent_message.call_args_list[0]
    assert primary_call.kwargs["target_agent"] == "koda"
    assert primary_call.kwargs["message"] == "Hey Koda, what do you think?"

    # Second call: observer (vice)
    observer_call = webhook.fire_agent_message.call_args_list[1]
    assert observer_call.kwargs["target_agent"] == "vice"
    assert observer_call.kwargs["message"] == "[OBSERVE: domo -> koda] Hey Koda, what do you think?"
    assert observer_call.kwargs["from_agent"] == "domo"


@pytest.mark.asyncio
async def test_observer_excluded_as_sender(event_store, webhook, router, agent_registry):
    """Observer is NOT CC'd when it is the sender of the agent_message."""
    await _register_agents_with_observer(agent_registry)

    await event_store.publish(EventCreate(
        source=EventSource.PRIME_AGENT,
        type=EventType.AGENT_MESSAGE,
        agent_id="vice",
        target_agent="koda",
        lod_0="Vice sends to Koda",
    ))

    # Only the primary fire to koda, no observer CC (vice is the sender)
    assert webhook.fire_agent_message.call_count == 1
    assert webhook.fire_agent_message.call_args.kwargs["target_agent"] == "koda"


@pytest.mark.asyncio
async def test_observer_excluded_as_target(event_store, webhook, router, agent_registry):
    """Observer is NOT CC'd when it is already the target of the agent_message."""
    await _register_agents_with_observer(agent_registry)

    await event_store.publish(EventCreate(
        source=EventSource.PRIME_AGENT,
        type=EventType.AGENT_MESSAGE,
        agent_id="domo",
        target_agent="vice",
        lod_0="Domo sends to Vice directly",
    ))

    # Only the primary fire to vice, no observer CC (vice is the target)
    assert webhook.fire_agent_message.call_count == 1
    assert webhook.fire_agent_message.call_args.kwargs["target_agent"] == "vice"
