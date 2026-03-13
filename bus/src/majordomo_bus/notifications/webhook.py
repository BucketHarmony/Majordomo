"""Async webhook notifier for n8n integration."""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass

import httpx

log = logging.getLogger(__name__)

_SENTINEL = object()  # pushed to queue to signal shutdown


@dataclass
class _WakeRequest:
    """A queued webhook fire request."""
    url: str
    data: dict
    agent_id: str | None


class WebhookNotifier:
    def __init__(
        self,
        agent_wake_url: str = "",
        haiku_assessment_url: str = "",
        wake_timeout: float = 120.0,
    ) -> None:
        self.agent_wake_url = agent_wake_url
        self.haiku_assessment_url = haiku_assessment_url
        self._client = httpx.AsyncClient(timeout=wake_timeout)

        # Wake queue state
        self._wake_queue: asyncio.Queue[_WakeRequest | object] = asyncio.Queue()
        self._agent_done = asyncio.Event()
        self._active_agent: str | None = None
        self._worker_task: asyncio.Task | None = None
        self._wake_timeout = wake_timeout
        self._shutdown = False

    async def start(self) -> None:
        """Start the background wake queue worker."""
        if self._worker_task is None:
            self._shutdown = False
            self._worker_task = asyncio.create_task(
                self._wake_worker(), name="wake-queue-worker"
            )
            log.info("Wake queue worker started (timeout=%.0fs)", self._wake_timeout)

    async def _wake_worker(self) -> None:
        """Process queued webhook fires one at a time."""
        while True:
            req = await self._wake_queue.get()
            if req is _SENTINEL:
                self._wake_queue.task_done()
                return

            agent_label = req.agent_id or "unknown"
            log.info(
                "Wake queue: firing webhook for agent %s (%s)",
                agent_label, req.data.get("type", "?"),
            )

            self._active_agent = req.agent_id
            self._agent_done.clear()

            # Fire the POST
            ok = await self._post(req.url, req.data)
            if not ok:
                log.warning(
                    "Wake queue: webhook POST failed for agent %s, proceeding",
                    agent_label,
                )
                self._active_agent = None
                self._wake_queue.task_done()
                continue

            # Wait for agent to publish a response, or timeout
            await self._wait_for_agent(agent_label)

            self._active_agent = None
            self._wake_queue.task_done()

    async def _wait_for_agent(self, agent_label: str) -> None:
        """Wait until agent publishes response or timeout elapses."""
        elapsed = 0.0
        poll_interval = 0.5
        while elapsed < self._wake_timeout:
            if self._shutdown:
                return
            try:
                await asyncio.wait_for(
                    self._agent_done.wait(),
                    timeout=min(poll_interval, self._wake_timeout - elapsed),
                )
                log.info("Wake queue: agent %s finished, proceeding", agent_label)
                return
            except asyncio.TimeoutError:
                elapsed += poll_interval
        log.warning(
            "Wake queue: agent %s timed out after %.0fs, proceeding",
            agent_label, self._wake_timeout,
        )

    def notify_agent_done(self, agent_id: str) -> None:
        """Signal that an agent has published its response.

        Called by the event store subscriber when a response event arrives.
        """
        if self._active_agent and self._active_agent == agent_id:
            log.debug("Wake queue: received done signal for agent %s", agent_id)
            self._agent_done.set()

    async def fire_agent_wake(
        self, event_id: str, summary: str, priority: str = "notable"
    ) -> bool:
        if not self.agent_wake_url:
            log.debug("No agent_wake_url configured, skipping webhook")
            return False
        return await self._post(self.agent_wake_url, {
            "event_id": event_id,
            "summary": summary,
            "priority": priority,
            "type": "watcher_alert",
        })

    async def fire_agent_wake_to(
        self, url: str, event_id: str, summary: str,
        priority: str = "notable", agent_id: str | None = None,
    ) -> bool:
        """Fire an agent wake to a specific URL (for multi-agent routing).

        Enqueues the request so agents are woken one at a time.
        """
        if not url:
            log.debug("No wake URL for agent %s, skipping", agent_id)
            return False
        data = {
            "event_id": event_id,
            "summary": summary,
            "priority": priority,
            "type": "watcher_alert",
            "agent_id": agent_id,
        }
        await self._wake_queue.put(_WakeRequest(url=url, data=data, agent_id=agent_id))
        log.info("Wake queue: enqueued wake for agent %s (depth=%d)",
                 agent_id, self._wake_queue.qsize())
        return True

    async def fire_agent_message(
        self, url: str, event_id: str, message: str,
        from_agent: str, target_agent: str,
    ) -> bool:
        """Fire an agent-to-agent message to a specific webhook URL.

        Enqueued so agents are messaged one at a time.
        """
        if not url:
            log.debug("No wake URL for agent %s, skipping agent message", target_agent)
            return False
        data = {
            "event_id": event_id,
            "message": message,
            "from_agent": from_agent,
            "target_agent": target_agent,
            "type": "agent_message",
        }
        await self._wake_queue.put(
            _WakeRequest(url=url, data=data, agent_id=target_agent)
        )
        log.info("Wake queue: enqueued agent_message for %s (depth=%d)",
                 target_agent, self._wake_queue.qsize())
        return True

    async def fire_haiku_assessment(
        self, event_id: str, summary: str
    ) -> bool:
        if not self.haiku_assessment_url:
            return False
        return await self._post(self.haiku_assessment_url, {
            "event_id": event_id,
            "summary": summary,
        })

    async def _post(self, url: str, data: dict) -> bool:
        try:
            resp = await self._client.post(url, json=data)
            if resp.status_code >= 400:
                log.warning("Webhook %s returned %d", url, resp.status_code)
                return False
            return True
        except Exception:
            log.exception("Webhook POST to %s failed", url)
            return False

    async def close(self) -> None:
        if self._worker_task is not None:
            self._shutdown = True
            self._agent_done.set()  # unblock any wait
            await self._wake_queue.put(_SENTINEL)  # unblock get()
            await self._worker_task
            self._worker_task = None
        await self._client.aclose()
