"""Health endpoint models."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel


class HealthResponse(BaseModel):
    status: str = "ok"
    uptime_seconds: float = 0.0
    event_count: int = 0
    last_event_timestamp: datetime | None = None
    watcher_enabled: bool = True
    circuit_breaker_state: str = "CLOSED"
    db_size_bytes: int = 0
