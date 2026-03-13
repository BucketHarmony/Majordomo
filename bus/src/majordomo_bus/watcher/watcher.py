"""Watcher — subscribes to sensor events, dispatches to triggers, publishes assessments."""

from __future__ import annotations

import logging
from typing import Any, TYPE_CHECKING

from majordomo_bus.models.event import Event, EventCreate, EventSource, EventType, Priority
from majordomo_bus.watcher.triggers.base import BaseTrigger
from majordomo_bus.watcher.triggers.motion import MotionTrigger
from majordomo_bus.watcher.triggers.person_state import PersonStateTrigger
from majordomo_bus.watcher.triggers.system_anomaly import SystemAnomalyTrigger

if TYPE_CHECKING:
    from majordomo_bus.db.agent_registry import AgentRegistry
    from majordomo_bus.notifications.webhook import WebhookNotifier
    from majordomo_bus.store.event_store import EventStore

log = logging.getLogger(__name__)


class Watcher:
    def __init__(
        self,
        event_store: "EventStore",
        webhook: "WebhookNotifier | None" = None,
        agent_registry: "AgentRegistry | None" = None,
        enabled: bool = True,
    ) -> None:
        self._store = event_store
        self._webhook = webhook
        self._registry = agent_registry
        self.enabled = enabled

        self.triggers: dict[str, BaseTrigger] = {
            "motion_threshold": MotionTrigger(),
            "person_state_change": PersonStateTrigger(),
            "system_anomaly": SystemAnomalyTrigger(),
        }

        # Register as subscriber
        event_store.subscribe(self._on_event)

    async def _on_event(self, event: Event) -> None:
        if not self.enabled:
            return
        if event.source != EventSource.SENSOR:
            return

        for trigger in self.triggers.values():
            result = trigger.evaluate(event)
            if result is None:
                continue

            summary = result.get("summary", "Assessment triggered")
            trigger_wake = result.get("trigger_wake", False)

            assessment = await self._store.publish(EventCreate(
                source=EventSource.WATCHER,
                type=EventType.ASSESSMENT,
                parent_id=event.id,
                priority=Priority.NOTABLE,
                trigger="watcher",
                lod_0=summary,
                lod_1=result,
                lod_2={
                    "trigger_data": result,
                    "sensor_event_id": event.id,
                    "sensor_lod1": event.lod_1,
                },
            ))

            if trigger_wake:
                if self._registry and self._webhook:
                    try:
                        agents = await self._registry.list_agents(enabled_only=True)
                        trigger_type = "watcher_alert"
                        for agent in agents:
                            if trigger_type in agent.get("wake_on", []) and agent.get("wake_url"):
                                await self._webhook.fire_agent_wake_to(
                                    url=agent["wake_url"],
                                    event_id=assessment.id,
                                    summary=summary,
                                    priority="notable",
                                    agent_id=agent["agent_id"],
                                )
                    except Exception:
                        log.exception("Failed to fire per-agent wakes")
                elif self._webhook:
                    await self._webhook.fire_agent_wake(
                        event_id=assessment.id,
                        summary=summary,
                        priority="notable",
                    )

    def get_config(self) -> dict[str, Any]:
        config: dict[str, Any] = {"enabled": self.enabled, "triggers": {}}
        for name, trigger in self.triggers.items():
            trigger_conf: dict[str, Any] = {"enabled": trigger.enabled}
            for attr in ("threshold", "cooldown_seconds", "debounce_seconds",
                         "gpu_temp_threshold", "gpu_util_threshold",
                         "cpu_threshold", "memory_threshold"):
                if hasattr(trigger, attr):
                    trigger_conf[attr] = getattr(trigger, attr)
            config["triggers"][name] = trigger_conf
        return config

    def update_config(self, config: dict[str, Any]) -> None:
        if "enabled" in config:
            self.enabled = config["enabled"]
        triggers_conf = config.get("triggers", {})
        for name, tconf in triggers_conf.items():
            if name in self.triggers:
                self.triggers[name].update_config(tconf)
