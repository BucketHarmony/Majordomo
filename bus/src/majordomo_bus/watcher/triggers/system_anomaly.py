"""W-07: System anomaly trigger."""

from __future__ import annotations

import time
from typing import Any

from majordomo_bus.models.event import Event
from majordomo_bus.watcher.triggers.base import BaseTrigger


class SystemAnomalyTrigger(BaseTrigger):
    name = "system_anomaly"
    enabled = False  # disabled by default — LLM inference causes natural CPU/GPU spikes

    def __init__(
        self,
        gpu_temp_threshold: float = 80.0,
        gpu_util_threshold: float = 95.0,
        gpu_util_sustained_seconds: float = 300.0,  # 5 minutes
        cpu_threshold: float = 90.0,
        memory_threshold: float = 90.0,
        cooldown_seconds: float = 300.0,
    ) -> None:
        self.gpu_temp_threshold = gpu_temp_threshold
        self.gpu_util_threshold = gpu_util_threshold
        self.gpu_util_sustained_seconds = gpu_util_sustained_seconds
        self.cpu_threshold = cpu_threshold
        self.memory_threshold = memory_threshold
        self.cooldown_seconds = cooldown_seconds

        self._gpu_util_high_since: float | None = None
        self._last_fire: dict[str, float] = {}

    def evaluate(self, event: Event) -> dict[str, Any] | None:
        if not self.enabled:
            return None
        if event.source.value != "sensor" or event.type.value != "sensor_reading":
            return None

        lod1 = event.lod_1
        if not lod1:
            return None

        now = time.monotonic()
        alerts: list[dict[str, Any]] = []

        # GPU temperature
        gpu_temp = lod1.get("gpu_temp")
        if gpu_temp is not None and float(gpu_temp) > self.gpu_temp_threshold:
            if self._check_cooldown("gpu_temp", now):
                alerts.append({
                    "metric": "gpu_temp",
                    "value": float(gpu_temp),
                    "threshold": self.gpu_temp_threshold,
                })

        # GPU utilization (sustained)
        gpu_util = lod1.get("gpu_util")
        if gpu_util is not None:
            if float(gpu_util) > self.gpu_util_threshold:
                if self._gpu_util_high_since is None:
                    self._gpu_util_high_since = now
                elif (
                    now - self._gpu_util_high_since >= self.gpu_util_sustained_seconds
                    and self._check_cooldown("gpu_util", now)
                ):
                    alerts.append({
                        "metric": "gpu_util",
                        "value": float(gpu_util),
                        "threshold": self.gpu_util_threshold,
                        "sustained_seconds": round(now - self._gpu_util_high_since, 1),
                    })
            else:
                self._gpu_util_high_since = None

        # CPU
        cpu = lod1.get("cpu_percent")
        if cpu is not None and float(cpu) > self.cpu_threshold:
            if self._check_cooldown("cpu", now):
                alerts.append({
                    "metric": "cpu",
                    "value": float(cpu),
                    "threshold": self.cpu_threshold,
                })

        # Memory
        mem = lod1.get("memory_percent")
        if mem is not None and float(mem) > self.memory_threshold:
            if self._check_cooldown("memory", now):
                alerts.append({
                    "metric": "memory",
                    "value": float(mem),
                    "threshold": self.memory_threshold,
                })

        if not alerts:
            return None

        parts = [f"{a['metric']}={a['value']}" for a in alerts]
        return {
            "trigger": self.name,
            "alerts": alerts,
            "summary": f"System anomaly: {', '.join(parts)}",
            "trigger_wake": True,
        }

    def _check_cooldown(self, metric: str, now: float) -> bool:
        last = self._last_fire.get(metric, 0.0)
        if now - last < self.cooldown_seconds:
            return False
        self._last_fire[metric] = now
        return True
