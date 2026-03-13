"""Agent-to-agent message router with guard rails."""

from __future__ import annotations

import logging
from datetime import datetime, timezone

from majordomo_bus.db.agent_registry import AgentRegistry
from majordomo_bus.db.config_store import ConfigStore
from majordomo_bus.models.event import Event, EventCreate, EventSource, EventType, Priority
from majordomo_bus.notifications.webhook import WebhookNotifier
from majordomo_bus.store.event_store import EventStore

log = logging.getLogger(__name__)

CONFIG_KEY = "agent_chat"


class AgentRouter:
    """Routes agent_message events to target agents with guard rails.

    Guard rails:
    - enabled: global kill switch (default off)
    - max_chain_depth: max agent_message events in a parent_id chain
    - cooldown_seconds: min seconds between fires from same source agent
    - allowed_pairs: explicit allow-list of [from, to] pairs (empty = all)
    """

    def __init__(
        self,
        event_store: EventStore,
        webhook: WebhookNotifier,
        agent_registry: AgentRegistry,
        config_store: ConfigStore,
    ) -> None:
        self._store = event_store
        self._webhook = webhook
        self._registry = agent_registry
        self._config = config_store
        self._last_fire: dict[str, datetime] = {}

        # Defaults — overridden by load_config()
        self.enabled: bool = False
        self.max_chain_depth: int = 6
        self.cooldown_seconds: int = 10
        self.allowed_pairs: list[list[str]] = []

        event_store.subscribe(self._on_event)

    async def load_config(self) -> None:
        """Load agent-chat config from the config store."""
        conf = await self._config.get(CONFIG_KEY, {})
        self.enabled = conf.get("enabled", False)
        self.max_chain_depth = conf.get("max_chain_depth", 6)
        self.cooldown_seconds = conf.get("cooldown_seconds", 10)
        self.allowed_pairs = conf.get("allowed_pairs", [])
        log.info(
            "AgentRouter config loaded: enabled=%s, max_chain_depth=%d, cooldown=%ds, pairs=%s",
            self.enabled, self.max_chain_depth, self.cooldown_seconds, self.allowed_pairs,
        )

    async def apply_config(self, conf: dict) -> None:
        """Apply config dict to the running router (called from config endpoint)."""
        self.enabled = conf.get("enabled", self.enabled)
        self.max_chain_depth = conf.get("max_chain_depth", self.max_chain_depth)
        self.cooldown_seconds = conf.get("cooldown_seconds", self.cooldown_seconds)
        self.allowed_pairs = conf.get("allowed_pairs", self.allowed_pairs)

    def get_config(self) -> dict:
        """Return current config as a dict."""
        return {
            "enabled": self.enabled,
            "max_chain_depth": self.max_chain_depth,
            "cooldown_seconds": self.cooldown_seconds,
            "allowed_pairs": self.allowed_pairs,
        }

    async def _on_event(self, event: Event) -> None:
        if not self.enabled:
            return
        if event.type != EventType.AGENT_MESSAGE:
            return

        target = event.target_agent
        if not target:
            return

        from_agent = event.agent_id or "unknown"

        # Guard rail 1: allowed pairs
        if self.allowed_pairs:
            pair = [from_agent, target]
            if pair not in self.allowed_pairs:
                log.info(
                    "AgentRouter: pair %s not in allowed_pairs, ignoring event %s",
                    pair, event.id,
                )
                return

        # Guard rail 2: chain depth
        if event.parent_id:
            chain_count = await self._store.count_chain_events(
                event.id, EventType.AGENT_MESSAGE.value,
            )
        else:
            chain_count = 1  # this event itself

        if chain_count > self.max_chain_depth:
            log.warning(
                "AgentRouter: chain depth %d exceeds max %d for event %s",
                chain_count, self.max_chain_depth, event.id,
            )
            await self._store.publish(EventCreate(
                source=EventSource.WATCHER,
                type=EventType.ASSESSMENT,
                priority=Priority.NOTABLE,
                parent_id=event.id,
                lod_0=f"Agent chat blocked: chain depth {chain_count} exceeds max {self.max_chain_depth}",
                lod_1={
                    "reason": "max_chain_depth",
                    "chain_count": chain_count,
                    "max": self.max_chain_depth,
                    "from_agent": from_agent,
                    "target_agent": target,
                },
            ))
            return

        # Guard rail 3: cooldown
        now = datetime.now(timezone.utc)
        last = self._last_fire.get(from_agent)
        if last and (now - last).total_seconds() < self.cooldown_seconds:
            elapsed = (now - last).total_seconds()
            log.info(
                "AgentRouter: cooldown for %s (%.1fs < %ds), ignoring event %s",
                from_agent, elapsed, self.cooldown_seconds, event.id,
            )
            await self._store.publish(EventCreate(
                source=EventSource.WATCHER,
                type=EventType.ASSESSMENT,
                priority=Priority.ROUTINE,
                parent_id=event.id,
                lod_0=f"Agent chat cooldown: {from_agent} fired {elapsed:.0f}s ago (min {self.cooldown_seconds}s)",
                lod_1={
                    "reason": "cooldown",
                    "from_agent": from_agent,
                    "target_agent": target,
                    "elapsed_seconds": elapsed,
                    "cooldown_seconds": self.cooldown_seconds,
                },
            ))
            return

        # Guard rail 4: target agent exists, is enabled, has wake_url
        agent = await self._registry.get_agent(target)
        if not agent:
            log.warning("AgentRouter: target agent '%s' not found", target)
            return
        if not agent.get("enabled", False):
            log.info("AgentRouter: target agent '%s' is disabled", target)
            return
        wake_url = agent.get("wake_url", "")
        if not wake_url:
            log.warning("AgentRouter: target agent '%s' has no wake_url", target)
            return

        # Fire webhook
        log.info(
            "AgentRouter: routing agent_message from %s to %s (event %s)",
            from_agent, target, event.id,
        )
        self._last_fire[from_agent] = now
        await self._webhook.fire_agent_message(
            url=wake_url,
            event_id=event.id,
            message=event.lod_0,
            from_agent=from_agent,
            target_agent=target,
        )

        # CC observer agents
        await self._cc_observers(event, from_agent, target)

    async def _cc_observers(self, event: Event, from_agent: str, target: str) -> None:
        """Notify observer agents about an agent_message they aren't party to."""
        agents = await self._registry.list_agents(enabled_only=True)
        for agent in agents:
            agent_id = agent["agent_id"]
            if agent_id in (from_agent, target):
                continue
            if "observer" not in agent.get("wake_on", []):
                continue
            wake_url = agent.get("wake_url", "")
            if not wake_url:
                continue
            log.info("AgentRouter: CC observer %s on agent_message %s", agent_id, event.id)
            message = f"[OBSERVE: {from_agent} -> {target}] {event.lod_0}"
            await self._webhook.fire_agent_message(
                url=wake_url,
                event_id=event.id,
                message=message,
                from_agent=from_agent,
                target_agent=agent_id,
            )
