"""LLM cost logging to SQLite and event bus."""

from __future__ import annotations

import json
import logging
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

import aiosqlite

log = logging.getLogger(__name__)

# Haiku pricing (per token) — update if pricing changes
HAIKU_PROMPT_PRICE = 0.80 / 1_000_000   # $0.80 per 1M input tokens
HAIKU_COMPLETION_PRICE = 4.00 / 1_000_000  # $4.00 per 1M output tokens


def estimate_cost(
    prompt_tokens: int, completion_tokens: int, model: str = ""
) -> float:
    return (prompt_tokens * HAIKU_PROMPT_PRICE) + (
        completion_tokens * HAIKU_COMPLETION_PRICE
    )


class CostLogger:
    def __init__(self, db: aiosqlite.Connection) -> None:
        self._db = db

    async def log_call(
        self,
        purpose: str,
        model: str,
        prompt_tokens: int,
        completion_tokens: int,
        cost_dollars: float,
        latency_ms: float,
        success: bool,
    ) -> str:
        call_id = str(uuid.uuid4())
        now = datetime.now(timezone.utc).isoformat()
        await self._db.execute(
            "INSERT INTO llm_cost_log "
            "(call_id, timestamp, purpose, model, prompt_tokens, completion_tokens, "
            "cost_dollars, latency_ms, success) "
            "VALUES (?,?,?,?,?,?,?,?,?)",
            (
                call_id,
                now,
                purpose,
                model,
                prompt_tokens,
                completion_tokens,
                cost_dollars,
                latency_ms,
                1 if success else 0,
            ),
        )
        await self._db.commit()
        return call_id

    async def get_cost_summary(self, period: str = "day") -> dict[str, Any]:
        now = datetime.now(timezone.utc)
        if period == "hour":
            since = now - timedelta(hours=1)
        elif period == "week":
            since = now - timedelta(weeks=1)
        else:
            since = now - timedelta(days=1)

        rows = await self._db.execute_fetchall(
            "SELECT purpose, COUNT(*) as calls, "
            "SUM(prompt_tokens) as pt, SUM(completion_tokens) as ct, "
            "SUM(cost_dollars) as cost "
            "FROM llm_cost_log WHERE timestamp >= ? AND success = 1 "
            "GROUP BY purpose",
            (since.isoformat(),),
        )

        by_purpose: dict[str, dict[str, Any]] = {}
        total_calls = 0
        total_pt = 0
        total_ct = 0
        total_cost = 0.0

        for r in rows:
            purpose = r[0]
            calls = r[1]
            pt = r[2] or 0
            ct = r[3] or 0
            cost = r[4] or 0.0
            by_purpose[purpose] = {
                "calls": calls,
                "prompt_tokens": pt,
                "completion_tokens": ct,
                "cost_dollars": round(cost, 6),
            }
            total_calls += calls
            total_pt += pt
            total_ct += ct
            total_cost += cost

        return {
            "period": period,
            "total_calls": total_calls,
            "total_prompt_tokens": total_pt,
            "total_completion_tokens": total_ct,
            "total_cost_dollars": round(total_cost, 6),
            "by_purpose": by_purpose,
        }
