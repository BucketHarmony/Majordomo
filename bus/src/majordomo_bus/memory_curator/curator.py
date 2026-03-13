"""Memory Curator — evaluates conversations for long-term memory storage."""

from __future__ import annotations

import json
import logging
from datetime import datetime, timedelta, timezone
from typing import Any, TYPE_CHECKING

from majordomo_bus.memory_curator.prompts import (
    CURATOR_SYSTEM,
    CURATOR_USER_TEMPLATE,
)
from majordomo_bus.models.event import (
    Event,
    EventCreate,
    EventSource,
    EventType,
    Priority,
)

if TYPE_CHECKING:
    from majordomo_bus.llm_gateway.gateway import LLMGateway
    from majordomo_bus.memory_curator.memory_writer import MemoryWriter
    from majordomo_bus.store.event_store import EventStore

log = logging.getLogger(__name__)


class MemoryCurator:
    def __init__(
        self,
        event_store: "EventStore",
        gateway: "LLMGateway",
        memory_writer: "MemoryWriter | None" = None,
        config_store: Any = None,
        base_threshold: float = 3.0,
        decay_factor: float = 0.5,
        max_per_exchange: int = 2,
        urgent_override: float = 9.0,
        enabled: bool = True,
    ) -> None:
        self._store = event_store
        self._gateway = gateway
        self._writer = memory_writer
        self._config_store = config_store
        self.base_threshold = base_threshold
        self.decay_factor = decay_factor
        self.max_per_exchange = max_per_exchange
        self.urgent_override = urgent_override
        self.enabled = enabled
        self._memories_today = 0
        self._last_reset_date: str = ""

        event_store.subscribe(self._on_event)

    async def _on_event(self, event: Event) -> None:
        # Check config store for live enabled toggle (no restart needed)
        if self._config_store:
            conf = await self._config_store.get("memory", {})
            self.enabled = conf.get("enabled", True)
        if not self.enabled:
            return
        # Evaluate agent responses for memory
        if (
            event.source == EventSource.PRIME_AGENT
            and event.type == EventType.RESPONSE
        ):
            await self._evaluate_conversation(event)

    async def _evaluate_conversation(self, response_event: Event) -> None:
        # Find the parent human message
        parent_id = response_event.parent_id
        if not parent_id:
            return

        human_event = await self._store.get_event(parent_id, lod=1)
        if not human_event:
            return

        human_text = ""
        if isinstance(human_event.data, dict):
            human_text = human_event.data.get("text", human_event.data.get("message", str(human_event.data)))
        elif isinstance(human_event.data, str):
            human_text = human_event.data

        response_text = ""
        if isinstance(response_event.lod_1, dict):
            response_text = response_event.lod_1.get("text", response_event.lod_1.get("response", str(response_event.lod_1)))
        elif response_event.lod_0:
            response_text = response_event.lod_0

        # Get recent sensor context
        sensor = await self._store.get_current(lod=1)
        sensor_context = str(sensor.data) if sensor else "No sensor data"

        # Get recent event summary
        since = datetime.now(timezone.utc) - timedelta(minutes=30)
        summary = await self._store.get_summary(since)
        event_summary = f"{summary.total_events} events, notable: {len(summary.notable_events)}"

        prompt = CURATOR_USER_TEMPLATE.format(
            human_message=human_text,
            agent_response=response_text,
            sensor_context=sensor_context,
            event_summary=event_summary,
        )

        result = await self._gateway.complete(
            prompt=prompt,
            system=CURATOR_SYSTEM,
            max_tokens=500,
            purpose="memory_curator",
        )

        if not result.success:
            log.warning("Memory curator LLM call failed: %s", result.error)
            await self._store.publish(EventCreate(
                source=EventSource.MEMORY_CURATOR,
                type=EventType.MEMORY_DECISION,
                parent_id=response_event.id,
                priority=Priority.NOTABLE,
                trigger="memory_curator",
                lod_0=f"ERROR: LLM call failed — {result.error}",
                lod_1={"error": result.error, "success": False},
            ))
            return

        # Parse response
        decision = self._parse_decision(result.response_text)
        importance = decision.get("importance", 0)
        should_store = decision.get("should_store", False)

        # Apply adaptive threshold
        self._reset_daily_counter()
        effective_threshold = self.base_threshold + (
            self._memories_today * self.decay_factor
        )

        # Urgent override
        if importance >= self.urgent_override:
            should_store = True
        elif importance < effective_threshold:
            should_store = False

        if should_store:
            self._memories_today += 1

        # Publish memory_decision event
        reasoning = decision.get("reasoning", "")
        memory_text = decision.get("memory_text", "")
        tags = decision.get("tags", {})

        # Write to Qdrant if decided to store
        write_result: dict[str, Any] = {}
        if should_store and self._writer and memory_text:
            memory_metadata = {
                "timestamp": response_event.timestamp.isoformat(),
                "importance": importance,
                "source": "agent_memory",
                **tags,
            }
            if response_event.agent_id:
                memory_metadata["agent_id"] = response_event.agent_id
            write_result = await self._writer.store(
                content=memory_text,
                metadata=memory_metadata,
            )
            if not write_result.get("stored"):
                log.warning("Memory write failed: %s", write_result.get("error"))

        if reasoning == "Parse error":
            lod_0 = f"ERROR: Failed to parse Haiku response (raw: {result.response_text[:80]})"
        elif should_store:
            lod_0 = f"Stored: {memory_text[:60]} (importance {importance})"
        else:
            lod_0 = f"No memory formed (importance {importance})"

        await self._store.publish(EventCreate(
            source=EventSource.MEMORY_CURATOR,
            type=EventType.MEMORY_DECISION,
            parent_id=response_event.id,
            priority=Priority.ROUTINE,
            trigger="memory_curator",
            lod_0=lod_0,
            lod_1={
                "should_store": should_store,
                "importance": importance,
                "reasoning": reasoning,
                "memory_text": memory_text,
                "tags": tags,
                "effective_threshold": effective_threshold,
                "memories_today": self._memories_today,
                "qdrant_point_id": write_result.get("point_id"),
            },
            lod_2={
                "input_human": human_text,
                "input_response": response_text,
                "curator_response": result.response_text,
                "sensor_context": sensor_context,
                "write_result": write_result,
            },
        ))

    def _parse_decision(self, text: str) -> dict[str, Any]:
        # Strip markdown code fences if present
        cleaned = text.strip()
        if cleaned.startswith("```"):
            # Remove opening fence (```json or ```)
            first_nl = cleaned.find("\n")
            if first_nl >= 0:
                cleaned = cleaned[first_nl + 1:]
            # Remove closing fence
            last_fence = cleaned.rfind("```")
            if last_fence >= 0:
                cleaned = cleaned[:last_fence]
            cleaned = cleaned.strip()

        try:
            start = cleaned.find("{")
            end = cleaned.rfind("}") + 1
            if start >= 0 and end > start:
                return json.loads(cleaned[start:end])
        except (json.JSONDecodeError, ValueError):
            pass

        # Fallback: try to repair truncated JSON (missing closing braces)
        try:
            start = cleaned.find("{")
            if start >= 0:
                fragment = cleaned[start:]
                # Count open vs close braces to see if truncated
                opens = fragment.count("{")
                closes = fragment.count("}")
                if opens > closes:
                    # Try adding missing closing braces
                    repaired = fragment + '"' + ("}" * (opens - closes))
                    result = json.loads(repaired)
                    log.info("Repaired truncated JSON from curator")
                    return result
        except (json.JSONDecodeError, ValueError):
            pass

        log.warning("Failed to parse curator response as JSON: %.80s", text)
        return {"importance": 0, "should_store": False, "reasoning": "Parse error"}

    def _reset_daily_counter(self) -> None:
        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        if today != self._last_reset_date:
            self._memories_today = 0
            self._last_reset_date = today
