"""Tests for Watcher and triggers."""

from __future__ import annotations

import pytest

from majordomo_bus.models.event import EventCreate, EventSource, EventType, Priority
from majordomo_bus.watcher.watcher import Watcher


@pytest.mark.asyncio
async def test_motion_trigger(event_store):
    watcher = Watcher(event_store=event_store, enabled=True)

    # Publish sensor event with high motion
    await event_store.publish(EventCreate(
        source=EventSource.SENSOR,
        type=EventType.SENSOR_READING,
        lod_0="Motion 20.5",
        lod_1={"motion": 20.5, "motion_baseline": 5.0},
    ))

    # Check that an assessment was published
    log = await event_store.get_log(source="watcher", type="assessment")
    assert len(log) == 1
    assert "Motion spike" in log[0].data


@pytest.mark.asyncio
async def test_motion_below_threshold(event_store):
    watcher = Watcher(event_store=event_store, enabled=True)

    await event_store.publish(EventCreate(
        source=EventSource.SENSOR,
        type=EventType.SENSOR_READING,
        lod_0="Motion 5.0",
        lod_1={"motion": 5.0},
    ))

    log = await event_store.get_log(source="watcher", type="assessment")
    assert len(log) == 0


@pytest.mark.asyncio
async def test_motion_cooldown(event_store):
    watcher = Watcher(event_store=event_store, enabled=True)
    watcher.triggers["motion_threshold"].cooldown_seconds = 9999  # long cooldown

    await event_store.publish(EventCreate(
        source=EventSource.SENSOR,
        type=EventType.SENSOR_READING,
        lod_0="Motion 20",
        lod_1={"motion": 20.0, "motion_baseline": 5.0},
    ))
    await event_store.publish(EventCreate(
        source=EventSource.SENSOR,
        type=EventType.SENSOR_READING,
        lod_0="Motion 25",
        lod_1={"motion": 25.0, "motion_baseline": 5.0},
    ))

    log = await event_store.get_log(source="watcher", type="assessment")
    # Only one should fire due to cooldown
    assert len(log) == 1


@pytest.mark.asyncio
async def test_system_anomaly_gpu_temp(event_store):
    watcher = Watcher(event_store=event_store, enabled=True)

    await event_store.publish(EventCreate(
        source=EventSource.SENSOR,
        type=EventType.SENSOR_READING,
        lod_0="GPU hot",
        lod_1={"gpu_temp": 85.0},
    ))

    log = await event_store.get_log(source="watcher", type="assessment")
    assert len(log) == 1
    assert "gpu_temp" in log[0].data


@pytest.mark.asyncio
async def test_watcher_disabled(event_store):
    watcher = Watcher(event_store=event_store, enabled=False)

    await event_store.publish(EventCreate(
        source=EventSource.SENSOR,
        type=EventType.SENSOR_READING,
        lod_0="Motion 99",
        lod_1={"motion": 99.0},
    ))

    log = await event_store.get_log(source="watcher", type="assessment")
    assert len(log) == 0


@pytest.mark.asyncio
async def test_watcher_config(event_store):
    watcher = Watcher(event_store=event_store, enabled=True)

    config = watcher.get_config()
    assert config["enabled"] is True
    assert "motion_threshold" in config["triggers"]

    watcher.update_config({"triggers": {"motion_threshold": {"threshold": 25.0}}})
    assert watcher.triggers["motion_threshold"].threshold == 25.0


@pytest.mark.asyncio
async def test_watcher_fires_per_agent(event_store, agent_registry):
    """With a registry containing 3 agents, watcher fires wake to each."""
    from unittest.mock import AsyncMock
    from majordomo_bus.notifications.webhook import WebhookNotifier

    # Register two agents with wake URLs
    await agent_registry.register("domo", {
        "display_name": "Domo",
        "wake_url": "http://n8n:5678/webhook/majordomo",
        "wake_on": ["watcher_alert"],
        "enabled": True,
    })
    await agent_registry.register("koda", {
        "display_name": "Koda",
        "wake_url": "http://n8n:5678/webhook/koda",
        "wake_on": ["watcher_alert"],
        "enabled": True,
    })

    webhook = WebhookNotifier()
    webhook.fire_agent_wake_to = AsyncMock(return_value=True)

    watcher = Watcher(
        event_store=event_store,
        webhook=webhook,
        agent_registry=agent_registry,
        enabled=True,
    )

    await event_store.publish(EventCreate(
        source=EventSource.SENSOR,
        type=EventType.SENSOR_READING,
        lod_0="Motion 20",
        lod_1={"motion": 20.0, "motion_baseline": 5.0},
    ))

    # All agents with watcher_alert in wake_on should have been woken
    assert webhook.fire_agent_wake_to.call_count == 3
    agent_ids = set()
    for call in webhook.fire_agent_wake_to.call_args_list:
        agent_ids.add(call.kwargs.get("agent_id"))
    assert "domo" in agent_ids
    assert "koda" in agent_ids
    assert "boda" in agent_ids
