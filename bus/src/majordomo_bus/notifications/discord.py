"""Discord webhook notifier — subscriber + agent tool."""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any
from zoneinfo import ZoneInfo

import httpx

from majordomo_bus.models.event import Event

log = logging.getLogger(__name__)

EMOJI = {
    "routine": "\U0001f7e2",   # green
    "notable": "\U0001f7e1",   # yellow
    "urgent": "\U0001f534",    # red
}


class DiscordNotifier:
    def __init__(
        self,
        webhook_url: str = "",
        urgent_webhook_url: str = "",
        per_trigger: dict[str, str] | None = None,
        timezone: str = "America/New_York",
        max_messages_per_hour: int = 30,
    ) -> None:
        self.webhook_url = webhook_url
        self.urgent_webhook_url = urgent_webhook_url
        self._tz = ZoneInfo(timezone)
        self.max_messages_per_hour = max_messages_per_hour
        self.per_trigger: dict[str, str] = per_trigger or {
            "motion_threshold": "log_only",
            "person_state_change": "notify",
            "system_anomaly": "urgent_notify",
            "scheduled_wake": "notify",
            "memory_decision": "log_only",
            "llm_call": "log_only",
            "budget_exceeded": "urgent_notify",
            "circuit_breaker": "urgent_notify",
        }
        self._client = httpx.AsyncClient(timeout=10.0)
        self._msg_count = 0
        self._current_hour = -1

    # -- rate limiting --

    def _check_rate_limit(self) -> bool:
        """Return True if under the rate limit, False if exceeded."""
        now = datetime.now(timezone.utc)
        hour = now.hour
        if hour != self._current_hour:
            self._current_hour = hour
            self._msg_count = 0
        if self._msg_count >= self.max_messages_per_hour:
            return False
        return True

    def _increment_counter(self) -> None:
        self._msg_count += 1

    # -- subscriber callback --

    async def on_event(self, event: Event) -> None:
        """Subscriber callback — route system events to Discord."""
        if not self.webhook_url:
            return

        trigger_name = self._infer_trigger(event)
        action = self.per_trigger.get(trigger_name, "log_only")

        if action == "log_only":
            return

        emoji = EMOJI.get(event.priority.value, "\U0001f7e2")
        local_ts = event.timestamp.astimezone(self._tz)
        ts = local_ts.strftime("%I:%M %p").lstrip("0")
        text = f"{emoji} [{ts}] {event.lod_0}"

        if action in ("notify", "urgent_notify"):
            await self._post(self.webhook_url, text)

        if action == "urgent_notify" and self.urgent_webhook_url:
            await self._post(self.urgent_webhook_url, text)

    def _infer_trigger(self, event: Event) -> str:
        if event.type.value == "assessment" and event.lod_1:
            return event.lod_1.get("trigger", "unknown")
        if event.type.value == "memory_decision":
            return "memory_decision"
        if event.type.value == "llm_call":
            return "llm_call"
        if event.type.value == "scheduled_wake":
            return "scheduled_wake"
        return "unknown"

    # -- public send (for tool endpoint) --

    async def send(self, text: str, urgent: bool = False) -> dict[str, Any]:
        """Send a message via the tool endpoint. Returns status dict."""
        url = self.urgent_webhook_url if urgent else self.webhook_url
        if not url:
            return {"sent": False, "error": "no webhook URL configured"}

        if not self._check_rate_limit():
            log.warning("Discord rate limit exceeded (%d/hr)", self.max_messages_per_hour)
            return {"sent": False, "error": "rate limit exceeded"}

        ok = await self._post(url, text)
        return {"sent": ok, "channel": "urgent" if urgent else "normal"}

    # -- low-level post --

    async def _post(self, url: str, text: str) -> bool:
        if not self._check_rate_limit():
            log.warning("Discord rate limit exceeded (%d/hr)", self.max_messages_per_hour)
            return False

        try:
            resp = await self._client.post(url, json={"content": text})
            if resp.status_code >= 400:
                log.warning("Discord webhook failed: %d %s", resp.status_code, resp.text[:200])
                return False
            self._increment_counter()
            return True
        except Exception:
            log.exception("Discord webhook failed")
            return False

    async def close(self) -> None:
        await self._client.aclose()
