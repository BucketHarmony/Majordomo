"""W-01: Motion threshold trigger."""

from __future__ import annotations

import time
from typing import Any

from majordomo_bus.models.event import Event
from majordomo_bus.watcher.triggers.base import BaseTrigger


class MotionTrigger(BaseTrigger):
    name = "motion_threshold"

    def __init__(
        self,
        threshold: float = 15.0,
        cooldown_seconds: float = 60.0,
    ) -> None:
        self.threshold = threshold
        self.cooldown_seconds = cooldown_seconds
        self._last_fire: float = 0.0

    def evaluate(self, event: Event) -> dict[str, Any] | None:
        if not self.enabled:
            return None
        if event.source.value != "sensor" or event.type.value != "sensor_reading":
            return None

        lod1 = event.lod_1
        if not lod1 or "motion" not in lod1:
            return None

        motion = float(lod1["motion"])
        if motion <= self.threshold:
            return None

        now = time.monotonic()
        if now - self._last_fire < self.cooldown_seconds:
            return None

        self._last_fire = now
        baseline = lod1.get("motion_baseline", self.threshold)
        multiplier = round(motion / max(baseline, 0.01), 1)

        return {
            "trigger": self.name,
            "motion": motion,
            "threshold": self.threshold,
            "baseline": baseline,
            "multiplier": multiplier,
            "summary": f"Motion spike {motion}, {multiplier}x baseline",
            "trigger_wake": True,
        }
