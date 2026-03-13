"""Tests for webhook wake queue serialization."""

from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, patch

import pytest

from majordomo_bus.notifications.webhook import WebhookNotifier


@pytest.mark.asyncio
async def test_queue_serializes_wake_calls():
    """Webhook fires should happen one at a time, not concurrently."""
    wh = WebhookNotifier(wake_timeout=5.0)
    await wh.start()

    fire_order: list[str] = []

    async def mock_post(url: str, data: dict) -> bool:
        agent = data.get("agent_id") or data.get("target_agent", "?")
        fire_order.append(f"start:{agent}")
        await asyncio.sleep(0.05)
        fire_order.append(f"end:{agent}")
        return True

    with patch.object(wh, "_post", side_effect=mock_post):
        # Enqueue two wakes
        await wh.fire_agent_wake_to(
            "http://fake/koda", "evt1", "alert", agent_id="koda"
        )
        await wh.fire_agent_wake_to(
            "http://fake/boda", "evt2", "alert", agent_id="boda"
        )

        # Let the worker fire koda
        await asyncio.sleep(0.15)
        # Koda POST done but worker is waiting for agent_done signal
        assert fire_order == ["start:koda", "end:koda"]

        # Signal koda finished
        wh.notify_agent_done("koda")
        await asyncio.sleep(0.15)

        # Now boda should have fired
        assert fire_order == [
            "start:koda", "end:koda",
            "start:boda", "end:boda",
        ]

        # Signal boda finished
        wh.notify_agent_done("boda")
        await asyncio.sleep(0.05)

    await wh.close()


@pytest.mark.asyncio
async def test_queue_timeout_proceeds():
    """If an agent doesn't respond within timeout, the queue moves on."""
    wh = WebhookNotifier(wake_timeout=0.3)
    await wh.start()

    call_urls: list[str] = []

    async def mock_post(url: str, data: dict) -> bool:
        call_urls.append(url)
        return True

    with patch.object(wh, "_post", side_effect=mock_post):
        await wh.fire_agent_wake_to(
            "http://fake/koda", "evt1", "alert", agent_id="koda"
        )
        await wh.fire_agent_wake_to(
            "http://fake/boda", "evt2", "alert", agent_id="boda"
        )

        # Don't signal koda done — let it timeout (0.3s)
        # After ~0.5s koda should have timed out and boda should have been fired
        await asyncio.sleep(0.6)

        # Both should have been called
        assert len(call_urls) == 2

        wh.notify_agent_done("boda")
        await asyncio.sleep(0.05)

    await wh.close()


@pytest.mark.asyncio
async def test_notify_wrong_agent_ignored():
    """Signalling a different agent_id doesn't unblock the current one."""
    wh = WebhookNotifier(wake_timeout=0.5)
    await wh.start()

    call_count = 0

    async def mock_post(url: str, data: dict) -> bool:
        nonlocal call_count
        call_count += 1
        return True

    with patch.object(wh, "_post", side_effect=mock_post):
        await wh.fire_agent_wake_to(
            "http://fake/koda", "evt1", "alert", agent_id="koda"
        )
        await asyncio.sleep(0.1)

        # Signal wrong agent
        wh.notify_agent_done("domo")
        await asyncio.sleep(0.1)

        # Worker should still be waiting for koda
        assert call_count == 1

        # Now signal the right agent
        wh.notify_agent_done("koda")
        await asyncio.sleep(0.05)

    await wh.close()


@pytest.mark.asyncio
async def test_agent_message_queued():
    """Agent-to-agent messages also go through the queue."""
    wh = WebhookNotifier(wake_timeout=5.0)
    await wh.start()

    with patch.object(wh, "_post", new_callable=AsyncMock, return_value=True):
        result = await wh.fire_agent_message(
            "http://fake/boda", "evt1", "hello", "koda", "boda"
        )
        assert result is True
        await asyncio.sleep(0.1)
        assert wh._post.call_count == 1

        # Signal boda done to unblock
        wh.notify_agent_done("boda")
        await asyncio.sleep(0.05)

    await wh.close()


@pytest.mark.asyncio
async def test_fire_agent_wake_legacy_not_queued():
    """Legacy fire_agent_wake (single URL) bypasses the queue."""
    wh = WebhookNotifier(
        agent_wake_url="http://fake/legacy",
        wake_timeout=5.0,
    )
    await wh.start()

    with patch.object(wh, "_post", new_callable=AsyncMock, return_value=True):
        result = await wh.fire_agent_wake("evt1", "alert")
        assert result is True
        wh._post.assert_called_once()

    await wh.close()


@pytest.mark.asyncio
async def test_haiku_assessment_not_queued():
    """Haiku assessment fires bypass the queue."""
    wh = WebhookNotifier(
        haiku_assessment_url="http://fake/haiku",
        wake_timeout=5.0,
    )
    await wh.start()

    with patch.object(wh, "_post", new_callable=AsyncMock, return_value=True):
        result = await wh.fire_haiku_assessment("evt1", "summary")
        assert result is True
        wh._post.assert_called_once()

    await wh.close()


@pytest.mark.asyncio
async def test_post_failure_proceeds():
    """If the webhook POST fails, the queue moves on to the next."""
    wh = WebhookNotifier(wake_timeout=5.0)
    await wh.start()

    call_urls: list[str] = []

    async def mock_post(url: str, data: dict) -> bool:
        call_urls.append(url)
        if "koda" in url:
            return False
        return True

    with patch.object(wh, "_post", side_effect=mock_post):
        await wh.fire_agent_wake_to(
            "http://fake/koda", "evt1", "alert", agent_id="koda"
        )
        await wh.fire_agent_wake_to(
            "http://fake/boda", "evt2", "alert", agent_id="boda"
        )

        # Koda fails, worker should skip waiting and fire boda immediately
        await asyncio.sleep(0.2)
        assert len(call_urls) == 2

        wh.notify_agent_done("boda")
        await asyncio.sleep(0.05)

    await wh.close()


@pytest.mark.asyncio
async def test_empty_url_returns_false():
    """Empty URLs are rejected without queueing."""
    wh = WebhookNotifier(wake_timeout=5.0)
    result = await wh.fire_agent_wake_to("", "evt1", "alert", agent_id="koda")
    assert result is False

    result = await wh.fire_agent_message("", "evt1", "hi", "koda", "boda")
    assert result is False

    await wh.close()
