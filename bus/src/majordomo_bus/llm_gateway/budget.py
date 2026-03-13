"""Token budget enforcement for LLM calls."""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone

import aiosqlite

log = logging.getLogger(__name__)


class BudgetTracker:
    def __init__(
        self,
        db: aiosqlite.Connection,
        max_tokens_per_call: int = 500,
        max_tokens_per_hour: int = 50_000,
        max_tokens_per_day: int = 500_000,
        max_cost_per_day: float = 5.00,
    ) -> None:
        self._db = db
        self.max_tokens_per_call = max_tokens_per_call
        self.max_tokens_per_hour = max_tokens_per_hour
        self.max_tokens_per_day = max_tokens_per_day
        self.max_cost_per_day = max_cost_per_day

    async def check_budget(self, requested_max_tokens: int) -> str | None:
        """Return an error string if budget would be exceeded, else None."""
        if requested_max_tokens > self.max_tokens_per_call:
            return (
                f"Requested {requested_max_tokens} tokens exceeds per-call max "
                f"of {self.max_tokens_per_call}"
            )

        now = datetime.now(timezone.utc)

        # Check hourly
        hour_ago = (now - timedelta(hours=1)).isoformat()
        rows = await self._db.execute_fetchall(
            "SELECT COALESCE(SUM(prompt_tokens + completion_tokens), 0) as total "
            "FROM llm_cost_log WHERE timestamp >= ? AND success = 1",
            (hour_ago,),
        )
        hourly_tokens = rows[0][0] if rows else 0
        if hourly_tokens >= self.max_tokens_per_hour:
            return f"Hourly token budget exhausted ({hourly_tokens}/{self.max_tokens_per_hour})"

        # Check daily
        day_ago = (now - timedelta(days=1)).isoformat()
        rows = await self._db.execute_fetchall(
            "SELECT COALESCE(SUM(prompt_tokens + completion_tokens), 0) as tokens, "
            "COALESCE(SUM(cost_dollars), 0.0) as cost "
            "FROM llm_cost_log WHERE timestamp >= ? AND success = 1",
            (day_ago,),
        )
        daily_tokens = rows[0][0] if rows else 0
        daily_cost = rows[0][1] if rows else 0.0

        if daily_tokens >= self.max_tokens_per_day:
            return f"Daily token budget exhausted ({daily_tokens}/{self.max_tokens_per_day})"
        if daily_cost >= self.max_cost_per_day:
            return f"Daily cost budget exhausted (${daily_cost:.4f}/${self.max_cost_per_day})"

        return None
