"""Agent registry backed by SQLite agents table."""

from __future__ import annotations

import json
import logging
from typing import Any

import aiosqlite

log = logging.getLogger(__name__)


class AgentRegistry:
    def __init__(self, db: aiosqlite.Connection) -> None:
        self._db = db

    async def list_agents(self, enabled_only: bool = False) -> list[dict[str, Any]]:
        sql = "SELECT * FROM agents"
        if enabled_only:
            sql += " WHERE enabled = 1"
        rows = await self._db.execute_fetchall(sql)
        return [self._row_to_dict(r) for r in rows]

    async def get_agent(self, agent_id: str) -> dict[str, Any] | None:
        rows = await self._db.execute_fetchall(
            "SELECT * FROM agents WHERE agent_id = ?", (agent_id,)
        )
        if not rows:
            return None
        return self._row_to_dict(rows[0])

    async def register(self, agent_id: str, data: dict[str, Any]) -> dict[str, Any]:
        await self._db.execute(
            "INSERT INTO agents (agent_id, display_name, agent_type, model, wake_url, wake_on, memory_enabled, enabled, config) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?) "
            "ON CONFLICT(agent_id) DO UPDATE SET "
            "display_name=excluded.display_name, agent_type=excluded.agent_type, "
            "model=excluded.model, wake_url=excluded.wake_url, wake_on=excluded.wake_on, "
            "memory_enabled=excluded.memory_enabled, enabled=excluded.enabled, config=excluded.config",
            (
                agent_id,
                data.get("display_name", agent_id),
                data.get("agent_type", "remote"),
                data.get("model", ""),
                data.get("wake_url", ""),
                json.dumps(data.get("wake_on", [])),
                1 if data.get("memory_enabled", True) else 0,
                1 if data.get("enabled", True) else 0,
                json.dumps(data.get("config", {})),
            ),
        )
        await self._db.commit()
        log.info("Registered agent: %s", agent_id)
        return await self.get_agent(agent_id)

    async def update(self, agent_id: str, updates: dict[str, Any]) -> dict[str, Any] | None:
        existing = await self.get_agent(agent_id)
        if not existing:
            return None
        merged = {**existing, **updates}
        return await self.register(agent_id, merged)

    async def delete(self, agent_id: str) -> bool:
        rows = await self._db.execute_fetchall(
            "SELECT agent_id FROM agents WHERE agent_id = ?", (agent_id,)
        )
        if not rows:
            return False
        await self._db.execute("DELETE FROM agents WHERE agent_id = ?", (agent_id,))
        await self._db.commit()
        log.info("Deleted agent: %s", agent_id)
        return True

    def _row_to_dict(self, row: aiosqlite.Row) -> dict[str, Any]:
        return {
            "agent_id": row["agent_id"],
            "display_name": row["display_name"],
            "agent_type": row["agent_type"],
            "model": row["model"],
            "wake_url": row["wake_url"],
            "wake_on": json.loads(row["wake_on"]),
            "memory_enabled": bool(row["memory_enabled"]),
            "enabled": bool(row["enabled"]),
            "config": json.loads(row["config"]),
        }
