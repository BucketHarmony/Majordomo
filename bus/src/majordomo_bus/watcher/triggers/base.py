"""Base trigger ABC for watcher rules."""

from __future__ import annotations

import abc
from typing import Any

from majordomo_bus.models.event import Event


class BaseTrigger(abc.ABC):
    """Base class for watcher trigger rules."""

    name: str = "base"
    enabled: bool = True

    @abc.abstractmethod
    def evaluate(self, event: Event) -> dict[str, Any] | None:
        """Evaluate an event. Return assessment data dict if triggered, else None."""

    def update_config(self, config: dict[str, Any]) -> None:
        """Update trigger configuration at runtime."""
        for key, value in config.items():
            if hasattr(self, key):
                setattr(self, key, value)
