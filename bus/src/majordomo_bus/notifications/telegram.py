"""Telegram ops channel notifier."""

from __future__ import annotations

import logging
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


class TelegramNotifier:
    def __init__(
        self,
        bot_token: str = "",
        ops_channel_id: str = "",
        main_chat_id: str = "",
        per_trigger: dict[str, str] | None = None,
        timezone: str = "America/New_York",
    ) -> None:
        self.bot_token = bot_token
        self.ops_channel_id = ops_channel_id
        self.main_chat_id = main_chat_id
        self._tz = ZoneInfo(timezone)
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

    async def on_event(self, event: Event) -> None:
        """Subscriber callback — decide whether to send to Telegram."""
        if not self.bot_token or not self.ops_channel_id:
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
            await self._send(self.ops_channel_id, text)

        if action == "urgent_notify" and self.main_chat_id:
            await self._send(self.main_chat_id, text)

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

    async def _send(self, chat_id: str, text: str) -> bool:
        url = f"https://api.telegram.org/bot{self.bot_token}/sendMessage"
        try:
            resp = await self._client.post(url, json={
                "chat_id": chat_id,
                "text": text,
                "parse_mode": "HTML",
            })
            if resp.status_code >= 400:
                log.warning("Telegram send failed: %d", resp.status_code)
                return False
            return True
        except Exception:
            log.exception("Telegram send failed")
            return False

    async def close(self) -> None:
        await self._client.aclose()
