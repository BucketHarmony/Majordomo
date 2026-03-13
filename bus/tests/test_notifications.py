"""Tests for notification subsystems."""

from __future__ import annotations

import pytest

from majordomo_bus.notifications.webhook import WebhookNotifier


@pytest.mark.asyncio
async def test_webhook_no_url():
    wh = WebhookNotifier(agent_wake_url="", haiku_assessment_url="")
    result = await wh.fire_agent_wake("id123", "test summary")
    assert result is False
    await wh.close()
