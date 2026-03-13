"""W-02: Person state change trigger."""

from __future__ import annotations

import time
from typing import Any

from majordomo_bus.models.event import Event
from majordomo_bus.watcher.triggers.base import BaseTrigger


class PersonStateTrigger(BaseTrigger):
    name = "person_state_change"

    def __init__(self, debounce_seconds: float = 5.0) -> None:
        self.debounce_seconds = debounce_seconds
        self._last_count: int | None = None
        self._last_change_time: float = 0.0
        self._pending_change: dict[str, Any] | None = None
        self._state_start: float = time.monotonic()

    def evaluate(self, event: Event) -> dict[str, Any] | None:
        if not self.enabled:
            return None
        if event.source.value != "sensor" or event.type.value != "sensor_reading":
            return None

        lod1 = event.lod_1
        if not lod1 or "person_count" not in lod1:
            return None

        count = int(lod1["person_count"])
        now = time.monotonic()

        if self._last_count is None:
            self._last_count = count
            self._state_start = now
            return None

        if count != self._last_count:
            if self._pending_change is None or self._pending_change["new_count"] != count:
                self._pending_change = {
                    "old_count": self._last_count,
                    "new_count": count,
                    "change_detected_at": now,
                }
                self._last_change_time = now
                return None

            # Debounce: has the new count persisted long enough?
            if now - self._pending_change["change_detected_at"] < self.debounce_seconds:
                return None

            old = self._pending_change["old_count"]
            new = self._pending_change["new_count"]
            duration = now - self._state_start
            action = "entered" if new > old else "left"
            face = lod1.get("face_identity", "unknown")

            self._last_count = new
            self._state_start = now
            self._pending_change = None

            summary = (
                f"Person {action} after {duration:.0f}s"
                if action == "left"
                else f"Person {action}"
            )

            return {
                "trigger": self.name,
                "action": action,
                "old_count": old,
                "new_count": new,
                "duration_seconds": round(duration, 1),
                "face_identity": face,
                "summary": summary,
                "trigger_wake": True,
            }
        else:
            # Count is the same as last — reset pending if any
            self._pending_change = None
            return None
