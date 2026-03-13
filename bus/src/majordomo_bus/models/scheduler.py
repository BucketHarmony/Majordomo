"""Scheduler task models."""

from __future__ import annotations

import enum
from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class TaskStatus(str, enum.Enum):
    PENDING = "pending"
    FIRED = "fired"
    CANCELLED = "cancelled"
    EXPIRED = "expired"


class TaskCreate(BaseModel):
    wake_at: datetime | None = None
    wake_in_minutes: int | None = None
    reason: str
    context: dict[str, Any] = Field(default_factory=dict)
    priority: str = "routine"
    recurrence: str | None = None  # "daily", "hourly", etc.
    cron: str | None = None
    created_by: str = "api"
    expires_in_minutes: int | None = None
    ignore_quiet_hours: bool = False


class TaskResponse(BaseModel):
    task_id: str
    wake_at: datetime
    reason: str
    context: dict[str, Any] = Field(default_factory=dict)
    priority: str = "routine"
    recurrence: str | None = None
    cron: str | None = None
    created_by: str = "api"
    expires_at: datetime | None = None
    status: TaskStatus = TaskStatus.PENDING
    created_at: datetime | None = None


class HeartbeatConfig(BaseModel):
    interval_minutes: int = 15
    enabled: bool = True
