"""Tests for Memory Curator."""

from __future__ import annotations

import pytest

from majordomo_bus.memory_curator.curator import MemoryCurator
from majordomo_bus.models.event import EventCreate, EventSource, EventType


@pytest.mark.asyncio
async def test_curator_evaluates_response(event_store, gateway):
    curator = MemoryCurator(
        event_store=event_store,
        gateway=gateway,
        enabled=True,
    )

    # Publish a human message
    msg = await event_store.publish(EventCreate(
        source=EventSource.HUMAN,
        type=EventType.MESSAGE,
        lod_0="Tell me about yourself",
        lod_1={"text": "Tell me about yourself"},
    ))

    # Publish agent response (triggers curator)
    await event_store.publish(EventCreate(
        source=EventSource.PRIME_AGENT,
        type=EventType.RESPONSE,
        parent_id=msg.id,
        lod_0="I am Majordomo",
        lod_1={"text": "I am Majordomo, your home agent."},
    ))

    # Curator should have published a memory_decision event
    log = await event_store.get_log(source="memory_curator", type="memory_decision")
    assert len(log) == 1


@pytest.mark.asyncio
async def test_curator_disabled(event_store, gateway):
    curator = MemoryCurator(
        event_store=event_store,
        gateway=gateway,
        enabled=False,
    )

    msg = await event_store.publish(EventCreate(
        source=EventSource.HUMAN,
        type=EventType.MESSAGE,
        lod_0="Test",
        lod_1={"text": "Test"},
    ))
    await event_store.publish(EventCreate(
        source=EventSource.PRIME_AGENT,
        type=EventType.RESPONSE,
        parent_id=msg.id,
        lod_0="Reply",
        lod_1={"text": "Reply"},
    ))

    log = await event_store.get_log(source="memory_curator")
    assert len(log) == 0


@pytest.mark.asyncio
async def test_curator_no_parent(event_store, gateway):
    """Response without parent_id should be skipped."""
    curator = MemoryCurator(
        event_store=event_store,
        gateway=gateway,
        enabled=True,
    )

    await event_store.publish(EventCreate(
        source=EventSource.PRIME_AGENT,
        type=EventType.RESPONSE,
        lod_0="Orphan response",
        lod_1={"text": "Orphan response"},
    ))

    log = await event_store.get_log(source="memory_curator")
    assert len(log) == 0
