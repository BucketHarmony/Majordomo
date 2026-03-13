"""Scheduler — heartbeat loop, task checker, webhook dispatch."""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timedelta, timezone
from typing import TYPE_CHECKING

from majordomo_bus.models.event import EventCreate, EventSource, EventType, Priority
from majordomo_bus.models.scheduler import TaskCreate
from majordomo_bus.scheduling.task_store import TaskStore

if TYPE_CHECKING:
    from majordomo_bus.db.agent_registry import AgentRegistry
    from majordomo_bus.notifications.webhook import WebhookNotifier
    from majordomo_bus.store.event_store import EventStore

log = logging.getLogger(__name__)


class Scheduler:
    def __init__(
        self,
        event_store: "EventStore",
        task_store: TaskStore,
        webhook: "WebhookNotifier | None" = None,
        agent_registry: "AgentRegistry | None" = None,
        heartbeat_interval_minutes: int = 15,
        heartbeat_enabled: bool = True,
    ) -> None:
        self._store = event_store
        self._task_store = task_store
        self._webhook = webhook
        self._registry = agent_registry
        self.heartbeat_interval_minutes = heartbeat_interval_minutes
        self.heartbeat_enabled = heartbeat_enabled

        self._pulse_count = 0
        self._heartbeat_task: asyncio.Task | None = None
        self._checker_task: asyncio.Task | None = None
        self._running = False

    async def start(self) -> None:
        self._running = True
        if self.heartbeat_enabled:
            self._heartbeat_task = asyncio.create_task(self._heartbeat_loop())
        self._checker_task = asyncio.create_task(self._task_check_loop())
        log.info("Scheduler started (heartbeat=%s, interval=%dm)",
                 self.heartbeat_enabled, self.heartbeat_interval_minutes)

    async def stop(self) -> None:
        self._running = False
        for t in (self._heartbeat_task, self._checker_task):
            if t:
                t.cancel()
                try:
                    await t
                except asyncio.CancelledError:
                    pass
        log.info("Scheduler stopped")

    async def _heartbeat_loop(self) -> None:
        while self._running:
            try:
                await asyncio.sleep(self.heartbeat_interval_minutes * 60)
                if not self._running:
                    break
                await self._fire_heartbeat()
            except asyncio.CancelledError:
                break
            except Exception:
                log.exception("Heartbeat error")

    async def _fire_heartbeat(self) -> None:
        self._pulse_count += 1
        now = datetime.now(timezone.utc)

        # Build summary
        sensor = await self._store.get_current(lod=1)
        sensor_summary = "no sensor data"
        if sensor and isinstance(sensor.data, dict):
            parts = []
            if "person_count" in sensor.data:
                count = sensor.data["person_count"]
                parts.append(f"{'Bucket present' if count > 0 else 'room empty'}")
            if "motion" in sensor.data:
                m = sensor.data["motion"]
                parts.append("quiet" if m < 5 else f"motion {m}")
            sensor_summary = ", ".join(parts) if parts else "sensors active"

        # Time since last human message
        human_events = await self._store.get_log(
            source="human", type="message", limit=1, order="desc"
        )
        last_human = ""
        if human_events:
            delta = (now - human_events[-1].timestamp).total_seconds()
            mins = int(delta // 60)
            last_human = f", last message {mins}min ago"

        # Pending tasks
        pending = await self._task_store.list_pending()
        tasks_info = f", {len(pending)} pending tasks" if pending else ""

        lod_0 = f"Pulse #{self._pulse_count}, {sensor_summary}{last_human}{tasks_info}"

        pulse_event = await self._store.publish(EventCreate(
            source=EventSource.HEARTBEAT,
            type=EventType.PULSE,
            priority=Priority.ROUTINE,
            trigger="heartbeat",
            lod_0=lod_0,
            lod_1={
                "pulse_number": self._pulse_count,
                "sensor_summary": sensor_summary,
                "pending_tasks": len(pending),
            },
        ))

        # Wake agents that subscribe to heartbeat
        if self._registry and self._webhook:
            try:
                agents = await self._registry.list_agents(enabled_only=True)
                for agent in agents:
                    if "heartbeat" in agent.get("wake_on", []) and agent.get("wake_url"):
                        await self._webhook.fire_agent_wake_to(
                            url=agent["wake_url"],
                            event_id=pulse_event.id,
                            summary=lod_0,
                            priority="routine",
                            agent_id=agent["agent_id"],
                        )
            except Exception:
                log.exception("Failed to fire per-agent heartbeat wakes")

    async def _task_check_loop(self) -> None:
        while self._running:
            try:
                await asyncio.sleep(10)  # check every 10 seconds
                if not self._running:
                    break

                # Expire overdue tasks
                await self._task_store.expire_overdue()

                # Fire due tasks
                due = await self._task_store.get_due_tasks()
                for task in due:
                    await self._fire_task(task)

            except asyncio.CancelledError:
                break
            except Exception:
                log.exception("Task checker error")

    # Map recurrence strings to timedelta offsets
    _RECURRENCE_DELTAS: dict[str, timedelta] = {
        "hourly": timedelta(hours=1),
        "daily": timedelta(days=1),
        "weekly": timedelta(weeks=1),
        "every_2h": timedelta(hours=2),
        "every_4h": timedelta(hours=4),
        "every_6h": timedelta(hours=6),
        "every_8h": timedelta(hours=8),
        "every_12h": timedelta(hours=12),
        "every_30m": timedelta(minutes=30),
    }

    async def _fire_task(self, task) -> None:
        await self._task_store.mark_fired(task.task_id)

        lod_0 = f"Scheduled wake: {task.reason}"
        event = await self._store.publish(EventCreate(
            source=EventSource.SCHEDULER,
            type=EventType.SCHEDULED_WAKE,
            priority=Priority(task.priority) if task.priority in ("routine", "notable", "urgent") else Priority.ROUTINE,
            trigger="scheduler",
            lod_0=lod_0,
            lod_1={
                "task_id": task.task_id,
                "reason": task.reason,
                "context": task.context,
                "created_by": task.created_by,
                "scheduled_at": task.created_at.isoformat() if task.created_at else None,
            },
        ))

        if self._registry and self._webhook:
            try:
                agents = await self._registry.list_agents(enabled_only=True)
                for agent in agents:
                    if "scheduled_wake" in agent.get("wake_on", []) and agent.get("wake_url"):
                        await self._webhook.fire_agent_wake_to(
                            url=agent["wake_url"],
                            event_id=event.id,
                            summary=lod_0,
                            priority=task.priority,
                            agent_id=agent["agent_id"],
                        )
            except Exception:
                log.exception("Failed to fire per-agent wakes for task %s", task.task_id)
        elif self._webhook:
            await self._webhook.fire_agent_wake(
                event_id=event.id,
                summary=lod_0,
                priority=task.priority,
            )

        # Reschedule recurring tasks
        if task.recurrence:
            await self._reschedule_recurring(task)

    async def _reschedule_recurring(self, task) -> None:
        """Create the next occurrence of a recurring task."""
        delta = self._RECURRENCE_DELTAS.get(task.recurrence)
        if delta is None:
            log.warning("Unknown recurrence %r for task %s — not rescheduling",
                        task.recurrence, task.task_id)
            return

        next_wake = task.wake_at + delta
        # If next_wake is already in the past (e.g. bus was down), advance to future
        now = datetime.now(timezone.utc)
        while next_wake <= now:
            next_wake += delta

        new_task = await self._task_store.create(TaskCreate(
            wake_at=next_wake,
            reason=task.reason,
            context=task.context,
            priority=task.priority,
            recurrence=task.recurrence,
            cron=task.cron,
            created_by=task.created_by,
        ))
        log.info("Rescheduled recurring task %r → %s at %s",
                 task.reason, new_task.task_id, next_wake.isoformat())
