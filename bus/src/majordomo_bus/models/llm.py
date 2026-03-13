"""LLM Gateway models."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class LLMCallResult(BaseModel):
    response_text: str
    prompt_tokens: int = 0
    completion_tokens: int = 0
    cost_dollars: float = 0.0
    latency_ms: float = 0.0
    model: str = ""
    success: bool = True
    error: str | None = None


class CostSummary(BaseModel):
    period: str
    total_calls: int = 0
    total_prompt_tokens: int = 0
    total_completion_tokens: int = 0
    total_cost_dollars: float = 0.0
    by_purpose: dict[str, dict[str, Any]] = Field(default_factory=dict)


class BudgetConfig(BaseModel):
    max_tokens_per_call: int = 500
    max_tokens_per_hour: int = 50_000
    max_tokens_per_day: int = 500_000
    max_cost_per_day: float = 5.00


class LLMConfig(BaseModel):
    model: str = "claude-haiku-4-5-20251001"
    dry_run: bool = False
    rate_limit_per_minute: int = 5
    queue_max_depth: int = 20
    timeout_seconds: int = 30


class CircuitBreakerState(BaseModel):
    state: str  # CLOSED, OPEN, HALF_OPEN
    failure_count: int = 0
    last_failure: datetime | None = None
    opened_at: datetime | None = None
