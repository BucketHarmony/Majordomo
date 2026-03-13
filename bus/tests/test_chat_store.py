"""Tests for ChatStore."""

from __future__ import annotations

import pytest

from majordomo_bus.models.event import EventCreate, EventSource, EventType


@pytest.mark.asyncio
async def test_chat_history_pairs(event_store, chat_store):
    # Publish 2 conversation pairs
    msg1 = await event_store.publish(EventCreate(
        source=EventSource.HUMAN,
        type=EventType.MESSAGE,
        lod_0="Hello there",
        lod_1={"text": "Hello there", "channel": "telegram"},
    ))
    await event_store.publish(EventCreate(
        source=EventSource.PRIME_AGENT,
        type=EventType.RESPONSE,
        parent_id=msg1.id,
        lod_0="Hi! How can I help?",
        lod_1={"text": "Hi! How can I help?"},
    ))

    msg2 = await event_store.publish(EventCreate(
        source=EventSource.HUMAN,
        type=EventType.MESSAGE,
        lod_0="What's the weather?",
        lod_1={"text": "What's the weather?", "channel": "chat"},
    ))
    await event_store.publish(EventCreate(
        source=EventSource.PRIME_AGENT,
        type=EventType.RESPONSE,
        parent_id=msg2.id,
        lod_0="It's sunny today",
        lod_1={"text": "It's sunny today"},
    ))

    pairs = await chat_store.get_chat_history(last=10)
    assert len(pairs) == 2
    assert pairs[0].human_event.data["text"] == "Hello there"
    assert pairs[0].response_event is not None
    assert pairs[0].response_event.data["text"] == "Hi! How can I help?"
    assert pairs[1].human_event.data["text"] == "What's the weather?"


@pytest.mark.asyncio
async def test_chat_history_with_no_response(event_store, chat_store):
    msg = await event_store.publish(EventCreate(
        source=EventSource.HUMAN,
        type=EventType.MESSAGE,
        lod_0="No reply yet",
        lod_1={"text": "No reply yet"},
    ))
    pairs = await chat_store.get_chat_history(last=10)
    assert len(pairs) == 1
    assert pairs[0].response_event is None


@pytest.mark.asyncio
async def test_chat_history_limit(event_store, chat_store):
    for i in range(5):
        msg = await event_store.publish(EventCreate(
            source=EventSource.HUMAN,
            type=EventType.MESSAGE,
            lod_0=f"Message {i}",
            lod_1={"text": f"Message {i}"},
        ))
        await event_store.publish(EventCreate(
            source=EventSource.PRIME_AGENT,
            type=EventType.RESPONSE,
            parent_id=msg.id,
            lod_0=f"Response {i}",
            lod_1={"text": f"Response {i}"},
        ))

    pairs = await chat_store.get_chat_history(last=2)
    assert len(pairs) == 2
    # Should be the most recent 2
    assert pairs[0].human_event.data["text"] == "Message 3"
    assert pairs[1].human_event.data["text"] == "Message 4"


@pytest.mark.asyncio
async def test_empty_chat(chat_store):
    pairs = await chat_store.get_chat_history(last=10)
    assert len(pairs) == 0


@pytest.mark.asyncio
async def test_chat_history_filtered_by_agent_id(event_store, chat_store):
    """Responses from two agents; filtering returns only the requested one."""
    msg = await event_store.publish(EventCreate(
        source=EventSource.HUMAN,
        type=EventType.MESSAGE,
        lod_0="Hello both",
        lod_1={"text": "Hello both"},
    ))
    await event_store.publish(EventCreate(
        source=EventSource.PRIME_AGENT,
        type=EventType.RESPONSE,
        parent_id=msg.id,
        agent_id="domo",
        lod_0="Hi from Domo",
        lod_1={"text": "Hi from Domo"},
    ))
    await event_store.publish(EventCreate(
        source=EventSource.PRIME_AGENT,
        type=EventType.RESPONSE,
        parent_id=msg.id,
        agent_id="koda",
        lod_0="Hi from Koda",
        lod_1={"text": "Hi from Koda"},
    ))

    # Filter for domo
    pairs_domo = await chat_store.get_chat_history(last=10, agent_id="domo")
    assert len(pairs_domo) == 1
    assert pairs_domo[0].response_event is not None
    assert pairs_domo[0].response_event.data["text"] == "Hi from Domo"

    # Filter for koda
    pairs_koda = await chat_store.get_chat_history(last=10, agent_id="koda")
    assert len(pairs_koda) == 1
    assert pairs_koda[0].response_event is not None
    assert pairs_koda[0].response_event.data["text"] == "Hi from Koda"

    # Unfiltered returns first response (domo, since it was published first)
    pairs_all = await chat_store.get_chat_history(last=10)
    assert len(pairs_all) == 1
    assert pairs_all[0].response_event is not None
